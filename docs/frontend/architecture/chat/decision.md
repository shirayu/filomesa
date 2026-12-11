# Decision Action

Chat and Decision models share one model selector on the chat page; Decision
candidates carry a translated badge. The selector's catalog is composed inside
the page from the existing chat and Decision candidates. Other chat-only
consumers (title generation, workflows, settings) keep receiving chat
candidates only, and `default_model` keeps its chat meaning: selecting a
Decision model is page state and never writes it.

The loaded message parts decide the composer for a non-empty session. Model
presence, model names, list previews, and any session field do not classify
content, so Decision history stays Decision after its model disappears. An
empty session uses the current page selection (chat initially) and does not
persist that purpose across navigation or reload. Selecting the other kind in a
session with content asks for confirmation and then moves to a new conversation;
cancelling changes nothing. A same-kind change stays in the session.

The Decision composer replaces the chat input: a dedicated form plus image
inputs reusing the composer's own attachments. Chat parameters, reasoning
effort, context usage, system prompt, text/audio attachments, and chat sending
are not offered. Unsupported attachments are never dropped silently; the run is
refused until the user removes them. Form fields show purpose names ("choose one
option", "rate on a scale", "yes/no judgement") instead of API type names.

The editable Decision draft is in-memory state for the current page boundary.
Navigation to another session or reload may discard it; it is not cached by
session. The first save that assigns an ID to a new session preserves the draft
that produced that save. A successful run leaves its state and questions in the
form for another edit or run. The explicit clear action removes those inputs and
the current attachments while keeping the selected model and saved messages.
Clear asks for confirmation when the composer holds any attachment or input, and
removing a question, option, or score row asks only when that row has input; an
empty row is removed without confirmation.

On session open or active-branch change, the Decision model is initialized from
the last input in that branch's validated root-to-tail order, including an
input-only tail. Timestamps, session-wide latest messages, and sibling inputs
never choose it. An explicit same-kind selection or input-card edit changes the
current draft model until the next session or branch change; catalog refresh and
appending to the branch do not reset it. A missing model is shown as
unavailable with no automatic substitution or chat fallback; the user selects
another Decision model explicitly.
Model guidance distinguishes catalog loading and load errors from a successful
empty catalog. When setup help is needed, it points to the llama-swap model
configuration reference and identifies the app's supported Decision capability
and minimum version, owned by the provider eligibility contract.

A Run is admitted only when the session content is loaded, the mutation runtime
is available, the selected model exists with the needed capability, and no held
result waits. A rejected Run makes no inference or save request and leaves the
draft, selection, and attachments unchanged. A branch ending in a Decision input
stays runnable: the new pair is parented on the captured branch tail, and the
save request includes that tail because batch save resolves a persisted parent
only through messages present in the request. A series rejection from the save
uses the normal error notification path; the inference result stays held, so
the user discards it before running again.

Each run captures an execution snapshot before inference: the session or
temporary-chat boundary, the parent message, and the stable IDs of the request
and result messages. Inference and saving are separate outcomes. A result that
could not be saved is held in the action and saved again with the identical
pair, so retries never call the decision model again and never duplicate the
pair; the backend's payload-identity check adopts a pair that already
committed. Leaving the initiating session or temporary chat drops an in-flight
or unsaved result instead of saving it into a different conversation, and the
in-memory result does not survive reload.

Decision messages render as typed request and result cards, not assistant
prose. Generic edit, resend, regenerate, and continue are not offered on them;
copy and delete remain, and a dedicated reuse action reopens the captured request for
editing and creates a new branch pair on explicit submission. Opening or editing
an input card makes no request and does not modify the stored message. A reuse
uses the current active branch tail as its append parent, even when the edited
card is older, and reuses image references stored on that input message. Results state
that probabilities are uncalibrated and that the decision model gives no
reasons.
