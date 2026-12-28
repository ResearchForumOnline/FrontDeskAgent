# OpenZero Integration

FrontDeskAgent is useful by itself, but it is designed to sit beside OpenZero.

## Event Bridge

Set:

```env
OPENZERO_WEBHOOK_URL=http://127.0.0.1:1024/api/frontdeskagent/event
OPENZERO_API_KEY=
```

FrontDeskAgent sends events such as:

- `lead.created`
- `call.lead_created`
- `appointment.requested`
- `knowledge.added`

The payload includes lead details, urgency, source, and summary.

## Context Endpoint

OpenZero can read:

```text
GET http://127.0.0.1:8088/api/openzero/context
```

This returns current stats, recent leads, public config, and capabilities.

## OpenZero As The First LLM Bridge

Fresh installs can keep `LLM_BACKEND=auto`. In auto mode, FrontDeskAgent tries the OpenZero local LLM bridge before Ollama, llama.cpp, hosted APIs, or rules mode:

```env
LLM_BACKEND=auto
OPENZERO_LLM_URL=http://127.0.0.1:1024/v1/chat/completions
OPENZERO_MODEL=local
OPENZERO_API_KEY=
```

On OpenZero 7.4 and 7.5, `local` follows the active model listed by the node. If that model is unavailable, automatic routing continues to the next configured provider. This can include a hosted provider when one has been configured.

Use `LLM_BACKEND=openzero` only when you want to force every model request through OpenZero.

## Using OpenZero 7.4

1. In your own [OpenZero node](https://github.com/ResearchForumOnline/OpenZero), start the local model and enable the model API. Use its model API key for chat. Keep this key in private server settings.
2. Set `OPENZERO_LLM_API_KEY` on the receptionist. Leave `OPENZERO_API_KEY` blank unless an event bridge needs it. Older configurations can continue to share the latter key between chat and events.
3. For local chat with a built-in rules fallback, use the settings below. Leave the webhook blank unless you have separately configured an event receiver. Restart FrontDeskAgent after changing settings.

```env
LLM_BACKEND=openzero
OPENZERO_LLM_URL=http://127.0.0.1:1024/v1/chat/completions
OPENZERO_MODEL=local
OPENZERO_WEBHOOK_URL=
```

4. Open the dashboard. A listed model confirms that the model API responded. Ask a test question with fictional details to confirm a complete reply. If the model is offline, the built-in receptionist can still collect an enquiry.

Choose `OPENZERO_MODEL=spectramind-q` to pin [SpectraMind Q ZChip Fit 3](https://github.com/ResearchForumOnline/OpenZero/blob/main/openzero/docs/FIT3.md) on a node already running it. Smaller models remain supported. Changing the setting does not install or start a 30 GB model.

The receptionist reads the sibling `/v1/models` endpoint once per turn. It sends no visitor text during this check. A bridge without model discovery (HTTP 404 or 405) still receives the configured model name via POST. For such bridges the dashboard cannot verify readiness. Automatic routing uses its existing short local timeout. The dedicated route uses `LLM_TIMEOUT_SECONDS`.

## Useful Combined Workflows

- FrontDeskAgent captures a lead, OpenZero creates a deeper staff brief.
- FrontDeskAgent logs a booking request, OpenZero checks local files or CRM exports.
- FrontDeskAgent handles first reply, OpenZero watches for missed handoffs.
- OpenZero can periodically call `/api/openzero/context` and produce an operator digest.
- OpenZero can call `/api/voice/speak` when Voicebox is enabled so important front-desk events can speak locally without a cloud voice provider.

## Website Receptionist Demo Pattern

The public FrontDeskAgent Online website demonstrates the idea with a small browser widget. Visitors can type or speak to a receptionist-style agent, receive an OpenZero-backed answer through the shared CallChat bridge, and hear a server Voicebox reply with browser speech as fallback. When native browser speech recognition is missing, the hosted demo can record a short WAV clip and use the CallChat local Vosk speech-to-text lane before asking the agent. The public demo keeps abuse controls in place without publishing operational thresholds, while production installs should use their own approved limits and business knowledge.

For production use, keep the public website demo separate from the private business agent:

- Public demo: short, rate-limited, product-aware, no secrets, no real customer records.
- Production agent: private knowledge base, approved scripts, real call/SMS/email/booking/CRM integrations, staff handoff rules, and customer-data controls.
- OpenZero route: use a local or private OpenZero-compatible endpoint for business-specific reasoning where possible.
- Voicebox route: use local Voicebox speech for staff alerts or demos when configured.

Do not expose private API keys, webhook secrets, call recordings, transcripts, customer details, or production OpenZero admin endpoints in public browser JavaScript.
