**Saha AI — AI-Powered Salary Negotiation Rehearsal**

Most people leave money on the table in salary negotiations not because they don't know what they want, but because they've never practiced saying it out loud. Saha AI is a live negotiation rehearsal platform that lets job candidates practice high-stakes salary conversations with AI-powered video avatars before the real thing.

**What it does**

A user opens Saha AI and watches a short demo: two live AI avatars — Demo Alex (candidate body double) and Demo Dana (hiring manager) — play out a scripted six-exchange negotiation in real time. Alex makes an ask, Dana pushes back, and the user studies Alex's moves and Dana's objections before taking the seat themselves.

Then the user clicks "Take Alex's seat." Both demo avatars tear down cleanly before practice starts. Now the user is Alex. Clicking "Connect Dana" opens Practice Dana as a live animated avatar with voice and video powered by Napster Companion API in conversation mode. The user speaks or types their opening offer, and Dana responds dynamically in character — different every time. Without live avatar credentials, Dana runs in text mode via Fireworks AI with a deterministic offline fallback.

Meanwhile, Coach Alex watches alongside the session, offering live whispers and a tip after each exchange. After six turns in text practice — or when the user finishes — a debrief and feedback flow summarises what landed well, where they gave ground too fast, and two or three exact scripts for the next round. "Practice again" resets for another attempt, and one-click deletion clears local data and vendor connections.

**The technology**

Saha AI coordinates four AI roles across two services. Napster Companion API powers three real-time WebRTC video and voice avatars — live sessions, not pre-rendered clips. Because the Napster Web SDK permits one widget per JavaScript context, the demo runs Demo Alex and Demo Dana in two isolated same-origin iframes, serializing Puppeteer talk commands with muted microphones and isolated demo credentials. Practice Dana uses a separate Conversation agent with explicit consent gates and live transcript reconciliation.

Fireworks AI (defaulting to DeepSeek V4.1 Flash, configurable server-side) powers the fourth agent, Coach Alex — whispers, tips, and debriefs — plus text-mode Dana replies. All API keys stay server-side; no credentials reach the browser.

**How it was built**

I designed the product, negotiation workflow, privacy boundaries, and architecture, and built Saha AI with a test-first multi-agent workflow orchestrated in Band using AI coding assistants (Claude, DeepSeek, Qwen, Gemini, and GPT models). Each stage moved from specification to deliberately failing contract tests before implementation, shipping only after tests went red-to-green across sixteen incremental stages.

**Who it's for**

Saha AI is for anyone preparing for a job offer conversation — first-time job seekers, engineers evaluating competing offers, or anyone who wants to hear Dana say "that's above our budget ceiling" in practice and know exactly what to say next.
