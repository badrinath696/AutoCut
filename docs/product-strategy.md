# Product strategy and commercial validation

**Planning direction approved by the owner on 19 December 2026; documentation candidate, not a release or implementation authorization.** Framework: Verification-Driven Agentic SDLC. See [evolution decisions](evolution.md), [current development status](current-status.md), [roadmap](11-development-roadmap.md) and [post-v1 roadmap](post-v1-roadmap.md).

## Product identity and boundaries

AutoCut is intended to transform existing footage into an editable first draft, with optional B-roll, recorded voice-over, background music, reference video and editing instructions. It must support a source-only workflow. Narration can guide visual selection; reference video can guide supported editing characteristics without contributing content unless separately imported as source. Initial content remains interviews, podcasts and talking-head footage; these are not the permanent product boundary. Windows desktop and local-first operation remain the accepted initial direction.

The proposed positioning is **AI-assisted first drafts with user-controlled refinement and preservation of approved work**. More advanced intent-preserving behavior is a hypothesis, not a proven commercial advantage. Avoid feature-for-feature parity with professional nonlinear editors or claims that existing competitors cannot do automatic editing. Do not claim a feature is built based on roadmap membership or describe an unqualified future workflow as supported.

The editorial lifecycle includes creative brief and capture, ingest and organizing, speech/visual analysis, narrative/reference guidance, editable draft, user review, finishing, verified delivery and project recovery/archiving. Some activities may be performed externally. Capture, planning, extensive finishing and team workflows are expansion candidates; they are not new v1.0 requirements. User instructions must not override source safety or validation.

## Target segments and adoption

| Segment | Hypothesized problem | Planning disposition |
|---|---|---|
| Independent talking-head and educational creators | Repetitive draft assembly and correction | Initial commercial research focus within supported input scope |
| Freelance editors serving similar content | Repeated first cuts, client changes and handoff | Adjacent research segment |
| Podcast and small production teams | Longer recordings, sync and review | After corresponding workflow maturity |
| Multilingual creators | Language switching, subtitle accuracy and editing context | Later language research |
| Documentary and interview editors | Narrative integrity and source evidence | Narrow ContextGuard research |
| Vlogs, travel, product videos, advertisements, events, scripted productions | Diverse footage, specialized narrative or continuity | Later expansion; validate separately |
| Studios, film and collaborative production | Complex handoff, finishing and coordination | Longer-term, not parity target |

Students and beginners may be useful early adopters; this is not demonstrated willingness to pay. Initial product success does not depend on access to professional interview participants. Desk research and self-administered tests are useful but do not establish demand.

A future adoption experiment may use a representative real-footage demonstration, a supported import-to-draft workflow, user correction and verified export, then measure a voluntary return for another project. A website, creator/educational community demonstrations, documentation and optional partnerships can be evaluated when a working demonstration exists. No outreach, marketing system or launch is authorized.

## Competitive landscape and positioning

Historical desk review (19 December 2026) identified overlapping offerings. Vendor documentation is evidence of advertised capabilities, not independent comparative quality or market share. Offer terms and capabilities can change; recheck before a product decision.

| Reference | Relevant established or advertised workflow | Implication |
|---|---|---|
| [Eddie AI](https://www.heyeddie.ai/features) | Narrative rough cuts, B-roll, scripted edits, multicamera | Core direct reference; no novelty claim from ordinary rough cuts |
| [Descript](https://www.descript.com/) | Text-based editing and AI assistance | Compare total correction effort and control, not number of AI tools |
| [Gling](https://www.gling.ai/ai-video-editor) | Retakes, captions and editor interchange | Creator workflow competition |
| [AutoCut plugin](https://www.autocut.com/en/) | AI editing plugins for Premiere and Resolve | Direct name overlap and some workflow overlap |
| [TimeBolt](https://www.timebolt.io/offline-video-editor) | Local silence/retake editing and transcription | Local-first alone is not unique |
| [Ugle](https://ugle.ai/) | Local multilingual transcription and media search | Multilingual/local support alone is not unique |
| [CapCut](https://www.capcut.com/) | Broad creator editing and templates | Selective workflow reference |
| [Premiere](https://www.adobe.com/in/products/premiere/) and [Resolve](https://www.blackmagicdesign.com/in/products/davinciresolve/) | Broad professional editing and finishing | Selective technical/UX references and potential interchange targets |

Potential differentiation: local processing with explicit limits, independently inspectable editing decisions, controllable revisions, reference guidance, professional interoperability and multilingual workflows where demonstrated. Do not assume novelty from their combination. Test whether these outcomes provide value compared with available alternatives and manual workflows.

## Measurement and business model

Total time to usable output includes import, analysis, generation, review, corrections and export. Predeclare the footage, workflow, comparison, quality rubric and tolerances before an experiment. Record draft acceptance, correction count/time, unintended changes, export success, repeat project use, resource use and support burden. A fast rough cut with extensive repair may not improve the complete workflow. For commercial evaluation, record voluntary activation, retention, paid conversion, actual service cost and consented feedback when a real product exists. No direct customer demand, willingness-to-pay, retention or profitability claim is established.

The free/paid local software, one-time license, subscription and usage-based remote service models observed in the market are alternatives, not copied plans. Evaluate an accessible local product, optional paid advanced capabilities, and transparently metered optional remote computing; potential professional/team editions are later hypotheses. Local execution may reduce per-job remote costs but does not remove maintenance, support, distribution or licensing costs. Do not set pricing, subscription entitlements, billing infrastructure, public revenue forecasts or cloud commitments before measuring real value, utilization, fixed and variable costs. For each service, measure contribution = net receipts minus variable costs; evaluate fixed costs separately. A consumer AI subscription, free API tier or development credits must not be assumed to cover commercial application processing.

## Working name and launch boundary

AutoCut remains the working name. An overlapping commercial editing product is documented at [autocut.com](https://www.autocut.com/en/). Plan a separate naming and availability review before public commercial launch; no replacement name, domain, trademark clearance or permission to rename is approved. Review natural pronunciation, relevance, discoverability, repository/package names, domains and appropriate trademark clearance. A search that finds no match does not establish legal availability. Preserve the existing repository, identifiers and working name in all current engineering tasks.

## Promotion and review

Apply [release acceptance](release-acceptance.md), the [research register](../engineering/research.md) and the [technology evaluation policy](technology-evolution.md). A validated workflow may be promoted by separate owner approval; an interesting hypothesis or competitor's advertisement cannot establish demand or production capability. Keep scope and commercial activities separate from AC-HARNESS-009-I.
