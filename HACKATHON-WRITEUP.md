# Saha AI — Hackathon Submission Write-up

## The Problem

Salary negotiation is one of the most consequential conversations most people ever have — yet almost nobody practices it. The gap between what candidates could earn and what they actually accept costs workers hundreds of thousands of dollars over a career. The reason isn't information: most people know what to say. The gap is practice. Real negotiation feels nothing like reading tips online.

## What We Built

**Saha AI** is a live negotiation practice environment where you rehearse a job-offer conversation with an AI-powered hiring manager before you have the real one. It is built as a multi-agent factory — a team of specialised AI agents (Lead, Builder, Verifier, Persona Architect, Napster Specialist) that designed, built, and certified the application autonomously from a product brief.

The app has three phases:

**Demo** — Watch a scripted best-practice negotiation between Alex (a candidate body double) and Dana (the AI hiring manager). Both are rendered as Napster real-time avatars — full face, lip-synced speech, running over WebRTC. The demo shows what a confident negotiation looks like so you know what you're aiming for.

**Practice** — Take Alex's seat. You type your side of the negotiation; Dana, powered by Fireworks AI (Llama 3.1 8B), responds as a realistic hiring manager with a specific budget ceiling and negotiation floor she won't reveal unless pressed. A real-time coach whisper intercepts your message before you send it and suggests a stronger version — a reframe, a curiosity question, a value anchor. You choose to use the suggestion or ignore it.

**Feedback** — After the conversation ends, Fireworks AI produces a coach summary: what moves worked, where you conceded too fast, what to try differently next time.

## The Technical Architecture

The frontend is a single-page Flask application that opens a Napster WebRTC data channel to Dana's avatar. When Fireworks returns Dana's reply, the text is routed to `sendCommand({type:"send_message", trigger_response:true})` — the avatar speaks the AI-generated line in real time. The backend (`app/rehearsal.py`) manages session state, probe injection (the hidden need Dana holds), and graceful fallback if the AI endpoint is unavailable.

The entire build was managed by a Band multi-agent factory: a Lead agent wrote specs and owned integration; a Verifier wrote deliberately-failing contract tests before each implementation; a Builder implemented against those tests; a Napster Specialist advised on the avatar SDK. Ten stages were shipped in two days, each with a contract-tested PR merged to `dev-v3`.

## Why It Matters

Negotiation is a skill, not a personality trait. The difference between a candidate who gets $138,000 with a sign-on bonus and one who accepts $125,000 is practice — specifically, the ability to stay calm, ask questions, and anchor value under pressure. Saha AI gives that practice on demand, with a realistic counterpart who pushes back, an in-the-moment coach, and a debrief that improves the next attempt.

For the hackathon: we demonstrated that a multi-agent AI factory can ship a production-quality user-facing product from brief to live demo in a single weekend, with every feature independently certified by a verifier agent before merge.
