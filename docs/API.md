# API

## Health

```http
GET /api/healthz
```

## Chat

```http
POST /api/chat
Content-Type: application/json

{"message":"I need an urgent plumber today in M14"}
```

Send a JSON object with a nonempty text message. Missing or non-text messages return HTTP 400 before the provider is called. The reply still includes reply, urgency and model_error.

Chat searches the latest 200 knowledge notes and passes up to five matches to the configured responder. The local ranker uses up to 48 distinct words from the first 4096 characters of the question. It normalizes Unicode, ignores common English question fillers and counts each matching whole word once. More matched terms win. Matching titles, then additional matching tags, then newer notes break ties. Use tags for alternate spellings, synonyms and plurals. The ZMath code receives only term counts and bit masks. Existing rules about which notes reach the configured chat provider still apply.

Within a single chat reply of at most 16,384 characters, the app keeps one copy of an adjacent repeated block of one to three plain sentences. Each sentence must match exactly, contain 18 to 280 characters and have at least four words. A single space or line break can separate sentences. A blank line stops the comparison. Numbers, quoted text and short exclamations keep their original wording. A new follow-up stays visible.

An explicit request such as “Please read the instructions twice” or “Repeat the message verbatim” keeps the model's original copies for that turn. The next message uses normal repetition checks again.

ZMath checks sentence sizes, permitted gaps and exact match flags. It receives only integers. No comparison crosses a visitor turn. Call, SMS and email webhooks keep their original transcripts.

## Call Webhook

```http
POST /api/webhook/call
Content-Type: application/json
X-FrontDeskAgent-Secret: optional-shared-secret

{
  "name": "Alex Customer",
  "phone": "+441234567890",
  "transcript": "Leak under sink, water still running, Manchester M14."
}
```

Returns:

```json
{"ok": true, "lead_id": 1, "sms": {"sent": false}}
```

## SMS Webhooks

Generic JSON:

```http
POST /api/webhook/sms
Content-Type: application/json
X-FrontDeskAgent-Secret: optional-shared-secret

{"from":"+441234567890","body":"Need a callback for an urgent leak in M14"}
```

## Email Webhook

```http
POST /api/webhook/email
Content-Type: application/json
X-FrontDeskAgent-Secret: optional-shared-secret

{"from":"caller@example.com","subject":"Quote request","body":"Can you call me tomorrow?"}
```

Use this with an email parser, n8n, Zapier, Make, or a mail gateway to turn inbound email into leads.

Twilio Messaging webhook:

```text
POST /sms/twilio
```

Use this as the inbound message webhook in Twilio. It returns TwiML and creates a lead.

## Voice Webhook

Twilio Voice:

```text
POST /voice/twilio
```

Set this as a Twilio Voice webhook. The first route asks the caller to speak. Twilio posts the speech result to `/voice/twilio/collect`, where FrontDeskAgent creates the lead, sends configured handoffs, and optionally transfers urgent calls.

## Outbound Callback

```http
POST /api/outbound/callback
Content-Type: application/json
X-FrontDeskAgent-Secret: optional-shared-secret

{"phone":"+441234567890","message":"Hello, your enquiry has been received."}
```

Works with `OUTBOUND_CALL_PROVIDER=twilio` or `OUTBOUND_CALL_PROVIDER=webhook`.

## Local Voice Output

```http
POST /api/voice/speak
Content-Type: application/json
X-FrontDeskAgent-Secret: optional-shared-secret

{"text":"New lead received. Please check the dashboard.","profile_id":"your-profile-id"}
```

When `VOICE_TTS_PROVIDER=voicebox`, FrontDeskAgent forwards the text to the local Voicebox REST API at `VOICEBOX_URL` using `VOICEBOX_ENDPOINT`, which defaults to `POST /generate`. The generated Voicebox payload uses `text`, optional `profile_id`, and `language`. If `WEBHOOK_SHARED_SECRET` is set, this endpoint requires `X-FrontDeskAgent-Secret`. This is intended for local staff alerts, agent speech, demos, and OpenZero-supervised workflows. It is not a phone carrier by itself.

## Website Knowledge Import

```http
POST /knowledge/import-url
Content-Type: application/x-www-form-urlencoded

url=https://company.example/services
```

Fetches public HTML, extracts readable page text, and stores it in the local knowledge base for review.

## Calendar Feed

```http
GET /calendar.ics?token=your-calendar-token
```

Subscribe from Google Calendar, Outlook, Apple Calendar, or Nextcloud. Entries are appointment requests and stay tentative unless a connected human or booking system confirms them.

## OpenZero Context

```http
GET /api/openzero/context
```

Returns public config, stats, recent leads, integration status, and capabilities.


## Local model and speech decisions

The embedded ZMath program now supplies the Auto route order for both status and generation. A healthy OpenZero node answers without probing later candidates. The next options are Ollama, llama.cpp and an API only when its URL and model are configured. If none can answer, the built-in receptionist still works. Explicitly selected backends retain their direct path. Automatic local timeouts stay within 2–8 seconds and API timeouts within 4–18 seconds.

Each model prompt admits up to five ranked notes and 6,000 characters of business knowledge, including headings and separators. Oversized notes are skipped as a whole, so a cut cannot turn a qualified price into an unconditional one. Shorten a long note or split it into self-contained entries if it is consistently skipped. This is a character budget. The selected model still applies its own token limit.

Voicebox receives one request of up to 5,000 characters. Longer text ends at the last complete sentence within the limit or at a word boundary if no sentence ends there. A successful result includes a boolean `truncated`. A single unbroken token longer than the limit produces a local error and no request.

[knowledge.zm](../frontdeskagent/knowledge.zm) receives counts, flags, bit masks and positions. Python handles text matching, the actual endpoints and permissions, database access and audio. Use `python scripts/check_zmath.py /path/to/zmath` with ZMath Code 0.1.12 and run `python -m pytest` for the independent route and boundary checks.
