# Changelog

## 0.4.0

- Automatic model selection now checks which engines are eligible and uses a timeout for each route. Explicit choices stay explicit.
- The prompt includes complete notes within 6,000 characters. Long spoken replies stop at a boundary within 5,000 characters and report truncation.
- [ZMath Code](https://github.com/ResearchForumOnline/ZMath-Code) runs these decisions through the packaged Python module. Python handles text, devices and connections.

## 0.3.1

- Keep one copy of a repeated one-, two- or three-sentence passage in a single chat reply. Preserve distinct appointment times, numbers, quoted text and follow-up questions.
- Preserve intentional copies when the visitor asks for a message twice or verbatim.
- Run the checks locally with the included ZMath module or Python fallback. A partially updated module leaves the original reply intact without repeating the provider request.
- Add offline regeneration checks for the shipped module. No database migration, extra service or model change is required.

## 0.3.0

- Find business notes using whole words. Repeating the same question word no longer gives a note extra weight. Matching titles and tags break ties.
- Remove adjacent copies of ordinary complete sentences within a single model reply. Preserve changed times, contact details and separate visitor requests.
- Reject malformed chat messages before calling a model.
- Include a local ZMath ranking module and a Python fallback. Existing installations need no new service, dependency, database migration or model change.
- Fix Python wheel builds that mistook the systemd directory for a second package. Include the web templates, styles and scripts in the wheel.

## 0.2.0 · 28 December 2026

- Follow the active OpenZero 7.4 model or pin an installed model including SpectraMind Q ZChip Fit 3.
- Check availability before sending a chat and avoid waiting on unused fallback services when OpenZero answers.
- Configure a separate key for local chat. Keep private provider error details out of the visitor response.
- On older bridges that only accept chat requests, retain the configured model name and report that readiness is unknown.

## 2026-07-06

- Added public-site live receptionist demo notes for frontdeskagent.online.
- Added documentation for the hosted local Vosk speech-to-text fallback used when browser speech recognition is unavailable.
- Documented the upgraded demo boundary: OpenZero-backed answers through the shared CallChat bridge, server Voicebox audio first, browser speech fallback, public abuse controls, and production phone flows handled through real approved integrations.
- Clarified that production deployments should connect Twilio or custom call webhooks, private business knowledge, CRM/booking routes, staff handoff rules, and optional Voicebox local speech.

## 2026-07-04

- Aligned the Voicebox integration with the current public Voicebox REST API: default `POST /generate`, `profile_id`, and `language`.
- Added `VOICEBOX_ENDPOINT` and `VOICEBOX_LANGUAGE` configuration.
- Hardened numeric environment parsing so malformed timeout/port values fall back safely.
- Protected `/api/voice/speak` with `X-FrontDeskAgent-Secret` when `WEBHOOK_SHARED_SECRET` is configured.
- Added optional Voicebox local voice output for staff alerts and `/api/voice/speak`.
- Added Voicebox lead-alert automation with `VOICEBOX_ALERT_ON_LEAD=true`.
- Documented the open-source voice route across README, API, integrations, OpenZero integration, and release discovery docs.
- Expanded public project documentation.
- Added roadmap and self-hosted business deployment guide.
- Added GitHub issue and pull request templates.
- Clarified the open-source repository boundary for private customer data, API keys, call recordings, and premium hosted services.

## 2026-07-02

- Added local-first AI routing documentation.
- Added OpenZero integration notes.
- Added CPU model guidance.
- Added integrations, deployment, API, and industry playbook documentation.
