"""Build an internal plan while its staged inputs remain protected."""

import json
import time
from pathlib import Path
from threading import Event

from ..concat_validation import (
    CadenceObserver,
    MappedInterval,
    MappingEvidence,
    ValidationError,
    common_interval,
    mapped_audio,
)
from ..decoded_evidence import EvidenceJob, FrameAccumulator, header_facts
from ..evidence import EvidencePhase, EvidenceTimeline
from ..process import MediaToolError, MediaToolErrorCategory, run_process_incremental
from ..resources import ResourceBudget, ResourceBudgetTracker, ResourceNotBudgetedError
from ..resources import ResourceDimension as D
from ..staging import StagingSession
from .compatibility import (
    PacketSpan,
    integer,
    observe_picture,
    rational,
    reference_facts,
    select,
)
from .models import AudioPolicy, Clip, Plan, Request
from .schedule import schedule

_LATER = {D.OUTPUT_BYTES, D.FFMPEG_PROCESS_MS, D.EVIDENCE_SPOOL_BYTES}
_TIMELINE = EvidenceTimeline.PER_CLIP_PRESENTATION


def _metadata(path: Path, executable: str, job: EvidenceJob, cancel: Event):
    data = bytearray()
    # Budget the pipe buffers plus retained JSON, decoder copies and object graph.
    reserve = 4 * 65536
    job.tracker.observe_peak(D.MEMORY_BYTES, reserve)

    def feed(chunk: bytes) -> None:
        job.tracker.observe_peak(
            D.MEMORY_BYTES, reserve + 32 * (len(data) + len(chunk))
        )
        data.extend(chunk)

    result = run_process_incremental(
        [
            executable,
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-show_entries",
            (
                "format=format_name:stream=index,codec_type,codec_name,width,height,"
                "sample_aspect_ratio,display_aspect_ratio,pix_fmt,field_order,color_space,color_transfer,"
                "color_primaries,color_range,time_base,start_pts,sample_rate,channels,channel_layout:"
                "stream_disposition=attached_pic:stream_tags=rotate:stream_side_data=side_data_type,rotation"
            ),
            "-of",
            "json",
            "-i",
            path,
        ],
        feed,
        resource_tracker=job.tracker,
        cancel_event=cancel,
        deadline_monotonic=job.deadline,
        deadline_check=job.check,
        failure_cleanup_deadline=job.cleanup_deadline,
    )
    if result.stderr.strip() or not result.consumer_finalized:
        raise ValidationError("Incomplete stream inspection")

    def unique(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise ValidationError("Duplicate metadata field")
            fields[key] = value
        return fields

    try:
        report = json.loads(data, object_pairs_hook=unique)
        streams = report["streams"]
        if report["format"]["format_name"] != "nut" or not isinstance(streams, list):
            raise ValidationError("Unsupported reference identification")
        if not all(isinstance(stream, dict) for stream in streams):
            raise ValidationError("Invalid stream records")
    except KeyError, TypeError, json.JSONDecodeError, UnicodeError, RecursionError:
        raise ValidationError("Invalid stream inspection output") from None
    job.tracker.consume(D.EVIDENCE_RECORD_COUNT, len(streams) + 1)
    job.check()
    return streams


def _packet_intervals(
    path: Path,
    executable: str,
    job: EvidenceJob,
    cancel: Event,
    streams: tuple[dict, dict],
):
    spans = {
        stream["index"]: PacketSpan(
            rational(stream.get("time_base"), "/"),
            integer(stream["start_pts"]) if "start_pts" in stream else None,
        )
        for stream in streams
    }

    def accept(record):
        name, fields = record
        index = integer(fields.get("stream_index"))
        if name != "packet" or index not in spans:
            raise ValidationError("Packet belongs to an unexpected stream")
        spans[index].accept(fields)

    # Select exactly the actual stream index on each bounded traversal. An
    # attached picture or intentionally unselected stream cannot supply anchors.
    for index in spans:

        def selected(record, index=index):
            if integer(record[1].get("stream_index")) != index:
                raise ValidationError("Packet selection mismatch")
            accept(record)

        parser = job._parser(selected)
        result = run_process_incremental(
            [
                executable,
                "-v",
                "error",
                "-select_streams",
                str(index),
                "-show_packets",
                "-show_entries",
                "packet=stream_index,pts,dts,duration:packet_side_data=side_data_type",
                "-of",
                "compact=p=1:nk=0:escape=c",
                "-i",
                path,
            ],
            parser.feed,
            resource_tracker=job.tracker,
            cancel_event=cancel,
            finalize_consumer=parser.finish,
            deadline_monotonic=job.deadline,
            deadline_check=job.check,
            failure_cleanup_deadline=job.cleanup_deadline,
        )
        if result.stderr.strip() or not result.consumer_finalized:
            raise ValidationError("Incomplete packet inspection")
    return tuple(spans[stream["index"]].interval() for stream in streams)


def _dimension_limits(tracker, width, height, *, output=False):
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ValidationError("Invalid dimensions")
    dimensions = (
        (D.OUTPUT_WIDTH_PX, D.OUTPUT_HEIGHT_PX, D.OUTPUT_PIXEL_COUNT)
        if output
        else (D.SOURCE_WIDTH_PX, D.SOURCE_HEIGHT_PX, D.SOURCE_PIXEL_COUNT)
    )
    for dimension, value in zip(
        dimensions, (width, height, width * height), strict=True
    ):
        tracker.check_value(dimension, value)


class Preflight:
    """Single-use owner of one staged job and its exact plan."""

    def __init__(
        self,
        request: Request,
        *,
        root: Path,
        budget: ResourceBudget,
        ffprobe: str,
        cancel: Event | None = None,
    ):
        if not isinstance(request, Request):
            raise TypeError("Expected a typed preflight request")
        self._request = Request.model_validate(request)
        self._root = root
        self._tracker = ResourceBudgetTracker(budget)
        self._executable = ffprobe
        self._cancel = Event() if cancel is None else cancel
        self._session: StagingSession | None = None
        self._plan: Plan | None = None
        self._evidence_job: EvidenceJob | None = None
        self._paths: tuple[Path, ...] = ()
        self._used = False
        self._cleanup_origin: int | None = None
        self._wall_origin = 0
        self._wall_deadline = 0

    def _cleanup_started(self) -> int:
        if self._cleanup_origin is None:
            self._cleanup_origin = time.monotonic_ns()
        return self._cleanup_origin

    def _cleanup_deadline(self) -> float:
        maximum = self._tracker.budget.maximum_for(D.CLEANUP_DEADLINE_MS)
        assert maximum is not None
        return self._cleanup_started() / 1_000_000_000 + maximum / 1000

    def _check_live(self):
        if self._cancel.is_set():
            raise MediaToolError(
                MediaToolErrorCategory.CANCELLED, "Preflight cancelled"
            )
        if time.monotonic_ns() >= self._wall_deadline:
            raise MediaToolError(
                MediaToolErrorCategory.TIMEOUT, "Preflight wall deadline expired"
            )

    def __enter__(self) -> Plan:
        if self._used:
            raise ValidationError("Preflight is single-use")
        self._used = True
        self._wall_origin = time.monotonic_ns()
        for dimension in D:
            if (
                dimension not in _LATER
                and self._tracker.budget.maximum_for(dimension) is None
            ):
                raise ResourceNotBudgetedError(dimension)
        wall_limit = self._tracker.budget.maximum_for(D.JOB_WALL_MS)
        assert wall_limit is not None
        self._wall_deadline = self._wall_origin + wall_limit * 1_000_000
        self._check_live()
        self._tracker.observe_peak(D.CONCURRENT_JOB_COUNT, 1)
        request = self._request
        _dimension_limits(
            self._tracker, request.output.width, request.output.height, output=True
        )
        session = StagingSession(
            tuple(source.path for source in request.sources),
            request.destination,
            root=self._root,
            tracker=self._tracker,
            cancellation=self._cancel,
            started_ns=self._wall_origin,
            cleanup_started_ns=self._cleanup_started,
        )
        staged = session.__enter__()
        self._session = session
        try:
            return self._build(staged)
        except BaseException as error:
            self.__exit__(type(error), error, error.__traceback__)
            raise

    def _build(self, staged) -> Plan:
        request = self._request
        output = request.output
        job = EvidenceJob(
            self._tracker,
            wall_started=self._wall_origin / 1_000_000_000,
            cleanup_deadline=self._cleanup_deadline,
        )
        self._evidence_job = job
        selections = []
        intervals = []
        for source, copy in zip(request.sources, staged, strict=True):
            self._check_live()
            job.check()
            path = copy.path
            streams = _metadata(path, self._executable, job, self._cancel)
            if header_facts(path, self._tracker).signature is not None:
                raise ValidationError("Contradictory NUT header evidence")
            video, audio = select(streams, source, request.audio_policy)
            _dimension_limits(self._tracker, video.get("width"), video.get("height"))
            if reference_facts(video, audio, output.rate) != output:
                raise ValidationError("Incompatible reference properties")
            context = object()
            video_index = video["index"]
            video_base = rational(video.get("time_base"), "/")
            observer = CadenceObserver(
                self._tracker, context, video_index, video_base, (output.rate,)
            )

            def observe(fields, observer=observer):
                observe_picture(fields)
                if (
                    integer(fields.get("width")),
                    integer(fields.get("height")),
                    fields.get("pix_fmt"),
                ) != (
                    output.width,
                    output.height,
                    output.pixel_format,
                ):
                    raise ValidationError(
                        "Decoded video properties contradict stream evidence"
                    )
                observer.accept(fields)

            video_acc = FrameAccumulator(
                video_index,
                "video",
                video_base,
                timeline=_TIMELINE,
                observer=observe,
                reference_video=True,
            )
            video_outcome = job.collect(
                self._executable,
                path,
                video_acc,
                EvidencePhase.INPUT_PREFLIGHT,
                self._cancel,
            )
            cadence = observer.finish(video_outcome, context)
            v = MappedInterval(
                context, video_index, _TIMELINE, cadence.start, cadence.end
            )
            audio_index = None
            audio_base = None
            if audio is None:
                interval = common_interval(v, None, "video_only", None)
            else:
                audio_index = audio["index"]
                video_packets, audio_packets = _packet_intervals(
                    path, self._executable, job, self._cancel, (video, audio)
                )
                audio_base = rational(audio.get("time_base"), "/")
                audio_acc = FrameAccumulator(
                    audio_index,
                    "audio",
                    audio_base,
                    sample_rate=48000,
                    timeline=_TIMELINE,
                )
                a = mapped_audio(
                    job.collect(
                        self._executable,
                        path,
                        audio_acc,
                        EvidencePhase.INPUT_PREFLIGHT,
                        self._cancel,
                    ),
                    context,
                )
                mapping = MappingEvidence(
                    context,
                    video_index,
                    audio_index,
                    _TIMELINE,
                    (
                        (video_packets[0], video_packets[0]),
                        (video_packets[1], video_packets[1]),
                    ),
                    (
                        (audio_packets[0], audio_packets[0]),
                        (audio_packets[1], audio_packets[1]),
                    ),
                )
                interval = common_interval(v, a, "require_audio", mapping)
            selections.append((video_index, audio_index, video_base, audio_base))
            intervals.append((interval.start, interval.end))
        placements = schedule(tuple(intervals), self._tracker)
        self._check_live()
        unavailable = tuple(
            key
            for key in (
                "color_space",
                "color_transfer",
                "color_primaries",
                "color_range",
                "rotation",
                "field_order",
            )
            if getattr(output, key) is None
        )
        if request.audio_policy is AudioPolicy.REQUIRE_AUDIO and output.layout is None:
            unavailable += ("layout",)
        self._paths = tuple(copy.path for copy in staged)
        self._plan = Plan(
            tuple(
                Clip(i, indices[0], indices[1], placement, indices[2], indices[3])
                for i, (indices, placement) in enumerate(
                    zip(selections, placements, strict=True)
                )
            ),
            output,
            request.audio_policy,
            request.destination,
            (*unavailable, "not_interlaced_flagged"),
        )
        return self._plan

    def protected_paths(self, plan: Plan) -> tuple[Path, ...]:
        if plan is not self._plan or self._session is None:
            raise ValidationError("Plan does not belong to this live preflight")
        self._check_live()
        session = self._session
        files = session._files[: len(plan.clips)]
        if (
            session._ops is None
            or session._job is None
            or tuple(owned.path for owned in files) != self._paths
            or len(self._paths) != len(plan.clips)
        ):
            raise ValidationError("Staged occurrence binding changed")
        session._ops.check_directory(*session._job)
        for owned in files:
            if owned.handle is None or owned.close_uncertain:
                raise ValidationError(
                    "Staged occurrence no longer has a verified protection handle"
                )
            session._ops.verify_file(owned.handle, owned.identity)
        self._check_live()
        return self._paths

    def __exit__(self, exc_type, exc, traceback):
        self._plan = None
        self._evidence_job = None
        self._paths = ()
        session, self._session = self._session, None
        if session is not None:
            session.__exit__(exc_type, exc, traceback)
