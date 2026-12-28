# Downloads And Releases

FrontDeskAgent is a CPU-first, self-hosted AI receptionist. It can run with OpenZero, Ollama, llama.cpp, OpenAI-compatible APIs, or the built-in fallback route.

## Public Links

| Need | Link |
| --- | --- |
| Website | <https://frontdeskagent.online/> |
| GitHub repository | <https://github.com/ResearchForumOnline/FrontDeskAgent> |
| Source ZIP | <https://github.com/ResearchForumOnline/FrontDeskAgent/archive/refs/heads/main.zip> |
| GitHub releases | <https://github.com/ResearchForumOnline/FrontDeskAgent/releases> |
| Companion playbooks | <https://github.com/ResearchForumOnline/FrontDeskAgent-Playbooks> |
| OpenZero | <https://github.com/ResearchForumOnline/OpenZero> |

## Local Install

```bash
git clone https://github.com/ResearchForumOnline/FrontDeskAgent.git
cd FrontDeskAgent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m frontdeskagent.setup_wizard
python -m frontdeskagent.app
```

## Server Install

Review first:

```bash
curl -fsSL https://raw.githubusercontent.com/ResearchForumOnline/FrontDeskAgent/main/install.sh -o install-frontdeskagent.sh
less install-frontdeskagent.sh
bash install-frontdeskagent.sh
```

## 0.3.1 installation and updates

The repository ZIP, installer checkout and Docker build context include the local knowledge ranker and chat echo checks. Keep both frontdeskagent/knowledge.zm and frontdeskagent/_knowledge_math.py. The generated Python code runs inside the existing process. A source-only copy missing the generated module falls back to equivalent checks in Python. No compiler, additional service, model download or database migration is needed to run the app.

Python wheels include the same ranker, Flask templates and static assets. Package discovery is limited to frontdeskagent. The systemd service and server installation scripts remain in the repository.

This update changes note ranking and repeated-sentence handling in chat. Model routing, admin access, voice settings, webhooks, lead and appointment storage are unchanged. Review [Chat](API.md#chat) for the exact matching rules.

Maintainers can regenerate the embedded module using [ZMath Code 0.1.11](https://github.com/ResearchForumOnline/ZMath-Code/releases/tag/v0.1.11) from the repository root.

~~~bash
python scripts/check_zmath.py zmath
python -m compileall frontdeskagent
python -m pytest
~~~

The checker generates a fresh module in a temporary directory and compares it with the shipped copy. After editing the ZMath source, use the same command with the explicit --write flag, review the generated diff and rerun the checks.

## Release Notes Should Cover

- install changes;
- model/backend changes for OpenZero, Ollama, llama.cpp, or hosted OpenAI-compatible providers;
- webhook changes for phone, SMS, email, CRM, booking, or calendar integrations;
- admin security changes;
- migration notes for existing leads, appointments, and knowledge-base data.

## Search-Friendly Summary

FrontDeskAgent is for self-hosted AI receptionist, AI front desk, local business chatbot, CPU-first AI agent, Twilio voice webhook, SMS intake, appointment request logging, OpenZero integration, Voicebox local voice output, Ollama receptionist, and local-first customer intake workflows.
