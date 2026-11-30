"""End-user rehearsal UI served at "/". Vanilla JS talking to /api/rehearsal.

OFFLINE MODE: the counterpart is a deterministic stand-in. The Napster avatar is
opt-in only: nothing connects on page load. Without server-side credentials the
avatar shows an honest "offline fallback" label and no live claim is made.

Stage 11 adds ``GET /avatar-frame``, a standalone iframe document that mounts one
Napster avatar per JavaScript context (the SDK is single-widget per window). The
parent demo page drives each frame with ``postMessage``.
"""
import json
import os
from html import escape as html_escape

from flask import Blueprint, Response, request

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Saha AI — Negotiation Practice</title>
<style>
*,*::before,*::after{box-sizing:border-box}
html{min-height:100%;background:#0b1220;overflow-x:hidden}
body{margin:0;min-height:100vh;background:#0b1220;color:#f4f7f8;font-family:Arial,Helvetica,sans-serif;-webkit-font-smoothing:antialiased;overflow-x:hidden}
button,textarea,input{font:inherit;cursor:pointer}
button:focus-visible,a:focus-visible,textarea:focus-visible,input:focus-visible{outline:2px solid #44d5bd;outline-offset:3px}
[hidden]{display:none !important}
p{margin:.4rem 0}

/* ---- ambient background ---- */
.app-shell{min-height:100vh;position:relative;overflow-x:hidden;background:radial-gradient(ellipse at 49% 24%,rgba(20,54,64,.22),transparent 46%),#0b1220}
.ambient{pointer-events:none;position:fixed;border-radius:999px;filter:blur(110px);opacity:.13}
.ambient-one{width:300px;height:300px;background:#16b89d;top:8%;left:-230px}
.ambient-two{width:280px;height:280px;background:#2b6377;bottom:3%;right:-200px}

/* ---- topbar ---- */
.topbar{position:relative;z-index:2;height:76px;max-width:1320px;margin:auto;padding:0 42px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid rgba(178,201,214,.09)}
.brand{display:inline-flex;gap:10px;align-items:center;text-decoration:none;color:#f4f7f8;font-size:17px;font-weight:650;letter-spacing:-.04em}
.brand-mark{width:27px;height:27px;border-radius:9px;display:grid;place-items:center;background:#44d5bd;color:#09211e;font-family:Georgia,serif;font-size:20px;font-style:italic}
.topbar-center{color:#92a1b1;font-size:12px;display:flex;align-items:center;gap:9px;letter-spacing:.02em}
.session-dot{width:7px;height:7px;display:inline-block;border-radius:50%;background:#44d5bd;box-shadow:0 0 12px rgba(68,213,189,.55)}

/* avatar mini controls (persistent, always in DOM) */
.avatar-mini{display:flex;align-items:center;gap:8px}
.avatar-mini button{font-size:9px;padding:6px 10px;border-radius:6px;border:1px solid rgba(178,201,214,.2);background:rgba(17,28,45,.8);color:#a3b2bd;transition:border-color .2s}
.avatar-mini button:hover{border-color:rgba(68,213,189,.4);color:#44d5bd}
.avatar-status-badge{font-size:9px;color:#82919f;letter-spacing:.05em}

/* ---- main content ---- */
.main-content{position:relative;z-index:1;width:min(1120px,calc(100% - 64px));min-height:calc(100vh - 126px);margin:0 auto;display:flex;flex-direction:column;justify-content:center;padding:48px 0 54px}
.screen-enter{animation:fade-up .42s ease both}
@keyframes fade-up{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:translateY(0)}}

/* ---- offline / mode banner ---- */
.mode-banner{font-size:9px;color:#82919f;letter-spacing:.05em;margin-bottom:16px;display:flex;align-items:center;gap:7px}
.mode-dot{width:5px;height:5px;border-radius:50%;background:#82919f;display:inline-block}

/* ---- lobby ---- */
.lobby{max-width:660px;width:100%;margin:0 auto;text-align:center}
.eyebrow{color:#73cbbd;font-size:9px;letter-spacing:.2em;font-weight:700;display:flex;justify-content:center;align-items:center;gap:10px;text-transform:uppercase}
.eyebrow-line{display:inline-block;width:21px;height:1px;background:#44d5bd}
.lobby h1{margin:18px 0 0;font-family:Georgia,'Times New Roman',serif;font-size:clamp(39px,5.2vw,57px);font-weight:400;line-height:1.05;letter-spacing:-.055em}
.lobby h1 span{color:#73d8c7;font-style:italic}
.lobby-copy{max-width:470px;margin:19px auto 29px;font-size:13px;line-height:1.8;color:#9baab8}
.people-row{max-width:500px;margin:0 auto;position:relative;display:grid;grid-template-columns:1fr 1fr;gap:16px;text-align:left}
.person-card{border:1px solid rgba(177,199,210,.14);border-radius:15px;padding:9px;background:linear-gradient(145deg,rgba(25,39,57,.9),rgba(15,26,42,.91));box-shadow:0 18px 50px rgba(0,0,0,.18)}
.avatar-frame{position:relative;overflow:hidden;border-radius:10px;aspect-ratio:1.28/1;background:linear-gradient(145deg,rgba(45,80,100,.4),rgba(20,35,55,.8))}
.avatar-frame::after{content:'';position:absolute;inset:35% 0 0;background:linear-gradient(transparent,rgba(8,15,25,.65));pointer-events:none}
.avatar-initials{position:absolute;inset:0;display:grid;place-items:center;font-family:Georgia,serif;font-size:clamp(32px,6vw,52px);color:rgba(68,213,189,.4)}
.avatar-live{position:absolute;z-index:1;left:10px;bottom:10px;display:inline-flex;align-items:center;gap:6px;color:#d2dadf;font-size:7px;font-weight:700;letter-spacing:.12em}
.avatar-live span{width:5px;height:5px;border-radius:50%;background:#44d5bd}
.person-info{padding:12px 7px 7px;display:flex;align-items:center;justify-content:space-between}
.person-info h2{margin:0;font-size:13px;font-weight:600}
.person-info p{margin:4px 0 0;color:#91a0ae;font-size:10px}
.person-number{color:#526272;font-family:Georgia,serif;font-size:18px}
.versus-mark{position:absolute;z-index:2;top:38%;left:50%;transform:translate(-50%,-50%);width:31px;height:31px;display:grid;place-items:center;border-radius:50%;background:#0e1928;border:1px solid #34474e;color:#7ed8ca;font-family:Georgia,serif;font-style:italic}
.primary-button{min-height:44px;border:0;border-radius:9px;padding:0 18px;display:inline-flex;align-items:center;justify-content:center;gap:10px;background:#44d5bd;color:#08201e;font-size:11px;font-weight:700;transition:background .2s,transform .2s}
.primary-button:hover{background:#65e4d0;transform:translateY(-1px)}
.lobby-cta{min-width:190px;margin-top:22px}
.reassurance{margin-top:16px;color:#82919f;font-size:9px;letter-spacing:.015em}
.reassurance-dot{display:inline-block;width:5px;height:5px;background:#44d5bd;border-radius:50%;margin:0 6px 1px 0}

/* ---- demo screen ---- */
.demo-screen,.practice-screen,.review-screen,.summary-screen{width:100%}
.screen-heading{display:flex;justify-content:space-between;align-items:end;margin-bottom:27px}
.screen-heading .eyebrow{justify-content:flex-start}
.screen-heading h1{font-family:Georgia,serif;font-size:38px;font-weight:400;margin:12px 0 0;letter-spacing:-.04em}
.screen-heading h1 span{color:#73d8c7;font-style:italic}
.round-chip{border:1px solid rgba(178,201,214,.16);border-radius:30px;color:#a3b2bd;padding:9px 12px;display:inline-flex;align-items:center;gap:8px;font-size:8px;letter-spacing:.12em}
.round-chip span{width:6px;height:6px;border-radius:50%;background:#44d5bd;box-shadow:0 0 8px rgba(68,213,189,.4)}
.demo-header-actions{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:flex-end}
.speak-toggle{border:1px solid rgba(178,201,214,.2);border-radius:30px;background:transparent;color:#a3b2bd;padding:9px 13px;font-size:8px;font-weight:700;letter-spacing:.1em;cursor:pointer;transition:color .2s,border-color .2s,background .2s}
.speak-toggle:hover{color:#d3dce1;border-color:rgba(178,201,214,.35)}
.speak-toggle[aria-pressed="true"]{border-color:rgba(68,213,189,.5);color:#73d8c7;background:rgba(68,213,189,.09)}
.demo-grid{display:grid;grid-template-columns:1fr 1.16fr 1fr;gap:16px;align-items:stretch}
.demo-person{padding:10px;border-radius:15px;border:1px solid rgba(178,201,214,.14);background:rgba(17,28,45,.78)}
.demo-person .avatar-frame{aspect-ratio:.88/1}
.demo-person-label,.participant-title{display:flex;align-items:center;gap:9px;padding:12px 4px 3px}
.demo-person-label strong,.participant-title strong{display:block;font-size:11px;font-weight:600}
.demo-person-label small,.participant-title small{display:block;margin-top:3px;color:#8e9daa;font-size:9px}
.speaker-mark{width:24px;height:24px;flex:0 0 24px;display:grid;place-items:center;border-radius:8px;font-size:9px;font-weight:700}
.alex-mark{background:rgba(68,213,189,.13);color:#70decd}
.dana-mark{background:rgba(157,133,226,.15);color:#c4b4f0}
.you-mark{background:rgba(225,174,98,.15);color:#edc07f}
.transcript-panel{min-height:300px;display:flex;flex-direction:column;border-radius:15px;border:1px solid rgba(178,201,214,.14);background:rgba(14,24,39,.88);overflow:hidden}
.transcript-head{padding:15px 17px;display:flex;justify-content:space-between;color:#93a2b0;font-size:8px;letter-spacing:.12em;border-bottom:1px solid rgba(178,201,214,.1)}
.demo-messages{flex:1;padding:17px 14px 12px;overflow-y:auto;max-height:360px}
.message-row{display:flex;gap:8px;align-items:flex-start;margin-bottom:15px}
.message-right{flex-direction:row-reverse}
.message-content{max-width:88%}
.message-name{color:#8fa0ad;font-size:8px;display:block;margin:2px 0 6px}
.message-right .message-name{text-align:right}
.bubble{padding:10px 12px;border-radius:2px 10px 10px 10px;color:#d3dce1;font-size:10px;line-height:1.65}
.bubble-alex{background:rgba(55,126,116,.18);border:1px solid rgba(68,213,189,.15)}
.bubble-dana{background:#192638;border:1px solid rgba(178,201,214,.1);border-radius:10px 2px 10px 10px}
.demo-bottom{display:flex;justify-content:space-between;align-items:center;margin-top:22px}
.text-button{border:0;color:#99a7b3;background:none;font-size:10px;display:inline-flex;align-items:center;gap:8px;padding:8px 0;cursor:pointer}
.finish-button{border:1px solid rgba(178,201,214,.16);color:#a4b0bb;background:transparent;border-radius:8px;display:inline-flex;align-items:center;gap:8px;padding:9px 12px;font-size:9px;cursor:pointer}

/* ---- practice screen (3-column) ---- */
.practice-heading{margin-bottom:20px}
.practice-grid{display:grid;grid-template-columns:1fr 1.18fr 1fr;gap:13px;align-items:stretch}
.coach-panel{margin-top:13px;border:1px solid rgba(178,201,214,.14);border-radius:14px;background:rgba(17,28,45,.82);padding:12px}
.coach-panel-head{display:flex;align-items:center;gap:9px;margin-bottom:8px}
.coach-panel-head strong{display:block;font-size:12px}
.coach-panel-head small{display:block;color:#8e9daa;font-size:9px;margin-top:2px}
.coach-hints{max-height:140px;overflow-y:auto;font-size:10px;line-height:1.6;color:#c0cbd2}
.coach-hint{padding:7px 9px;margin:0 0 6px;border-radius:8px;background:rgba(68,213,189,.08);border:1px solid rgba(68,213,189,.16)}
.coach-hint b{color:#7ad5c6;font-weight:700}
.coach-placeholder{color:#82919f;font-size:10px;margin:0}
.debrief-card{max-width:760px;width:100%;margin:0 auto;border:1px solid rgba(178,201,214,.14);border-radius:15px;background:rgba(17,28,45,.85);padding:22px}
.debrief-card h1{font-family:Georgia,serif;font-weight:400;font-size:34px;margin:0 0 14px;letter-spacing:-.04em}
.debrief-card h2{color:#7ad5c6;font-size:9px;letter-spacing:.14em;text-transform:uppercase;margin:18px 0 6px}
.debrief-card ul,.debrief-card ol{margin:0;padding-left:20px;color:#c0cbd2;font-size:11px;line-height:1.7}
.debrief-card p{color:#c0cbd2;font-size:12px;line-height:1.7}
.practice-card{border:1px solid rgba(178,201,214,.14);border-radius:14px;background:rgba(17,28,45,.82);padding:12px;min-width:0}
.practice-card-top{display:flex;align-items:center;justify-content:space-between;min-height:34px}
.practice-card-top .participant-title{padding:0}
.speaking-tag{color:#80d6c7;font-size:7px;letter-spacing:.1em;display:flex;gap:6px;align-items:center}
.speaking-tag span{width:5px;height:5px;border-radius:50%;background:#44d5bd;box-shadow:0 0 8px rgba(68,213,189,.5)}
.reference-tag{color:#81909c;border:1px solid rgba(178,201,214,.14);border-radius:5px;padding:5px 6px;font-size:6px;letter-spacing:.1em}
.practice-avatar{margin-top:12px}
.avatar-compact{aspect-ratio:1.42/1}
.caption-box{margin-top:11px;padding:10px 11px;border-radius:8px;background:rgba(8,17,29,.55);border:1px solid rgba(178,201,214,.08)}
.caption-label{color:#7ad5c6;font-size:7px;letter-spacing:.13em;font-weight:700}
.caption-box p,.reference-caption p{color:#c0cbd2;font-size:9px;line-height:1.6;margin:6px 0 0}
.camera-toggle{display:inline-flex;align-items:center;gap:6px;border:1px solid rgba(178,201,214,.14);border-radius:6px;background:#132033;color:#9eacb7;padding:6px 8px;font-size:8px;cursor:pointer}
.camera-active{color:#72d7c7;border-color:rgba(68,213,189,.4)}
.camera-stage{position:relative;height:220px;margin-top:12px;border-radius:9px;background:radial-gradient(ellipse at 50% 40%,rgba(45,82,86,.36),transparent 55%),linear-gradient(145deg,#172739,#111c2c);border:1px solid rgba(178,201,214,.09);display:grid;place-items:center;overflow:hidden}
.camera-placeholder{display:flex;flex-direction:column;align-items:center;gap:7px;color:#bdc9cf;font-size:10px}
.camera-placeholder small{color:#82919f;font-size:8px}
.camera-orbit{position:relative;width:54px;height:54px;display:grid;place-items:center;margin-bottom:4px;border:1px solid rgba(68,213,189,.3);border-radius:50%}
.camera-initial{display:grid;place-items:center;width:38px;height:38px;border-radius:50%;background:rgba(68,213,189,.14);color:#80dfd0;font-family:Georgia,serif;font-size:16px}
.camera-pulse{position:absolute;width:6px;height:6px;border-radius:50%;background:#44d5bd;right:1px;top:3px;box-shadow:0 0 0 3px rgba(68,213,189,.13)}
.camera-video{position:absolute;width:100%;height:100%;object-fit:cover;transform:scaleX(-1)}
.camera-label{position:absolute;bottom:8px;left:9px;color:#f1f4f3;font-size:7px;letter-spacing:.1em;display:flex;align-items:center;gap:6px}
.camera-label span{width:5px;height:5px;border-radius:50%;background:#44d5bd}
.camera-error{position:absolute;inset:auto 8px 8px;border-radius:6px;padding:6px;background:rgba(8,15,25,.86);color:#f2c4a2;font-size:8px;text-align:center}
.reply-form{margin-top:12px}
.reply-form label{display:block;color:#c4cdd2;font-size:9px;margin-bottom:7px}
.reply-form input{display:block;width:100%;border:1px solid rgba(178,201,214,.15);border-radius:8px;padding:9px 10px;color:#e9eeee;background:rgba(8,16,27,.58);font-size:9px;line-height:1.5}
.reply-form input::placeholder{color:#677887}
.reply-actions{display:flex;justify-content:space-between;align-items:center;margin-top:8px}
.reply-actions > span{color:#788995;font-size:7px}
.send-button{display:inline-flex;align-items:center;gap:7px;border:0;border-radius:6px;padding:7px 10px;background:#44d5bd;color:#09211f;font-size:8px;font-weight:700;cursor:pointer}
.send-button:disabled{opacity:.42;cursor:not-allowed}
.reference-card{opacity:.72}
.reference-avatar .avatar-frame{filter:saturate(.64)}
.reference-caption{margin-top:11px;padding:10px 11px;border-radius:8px;border:1px dashed rgba(178,201,214,.16);background:rgba(8,17,29,.44)}
.reference-caption .caption-label{color:#9cabc2}
.reference-caption p{font-family:Georgia,serif;font-style:italic}

/* napster-avatar slot within practice */
#napster-avatar{width:100%;border-radius:8px;overflow:hidden;min-height:100px;background:rgba(8,16,27,.4)}
#napster-avatar video,#napster-avatar audio{max-width:100%;display:block}
#avatar-label{color:#9baab8;font-size:9px;text-align:center;padding:12px 8px;margin:0}

/* ---- whisper panel ---- */
.whisper-panel{position:relative;max-width:620px;margin:15px auto 0;width:100%;display:grid;grid-template-columns:35px 1fr auto;gap:10px;align-items:center;padding:12px 14px;background:linear-gradient(110deg,rgba(64,54,34,.88),rgba(43,38,31,.94));border:1px solid rgba(229,183,104,.27);border-radius:12px;box-shadow:0 9px 35px rgba(0,0,0,.18)}
.whisper-icon{width:32px;height:32px;border-radius:10px;background:rgba(234,190,111,.14);color:#efc87f;display:grid;place-items:center;font-size:18px}
.whisper-copy > span{color:#d7b974;font-size:7px;letter-spacing:.13em;font-weight:700;display:block}
.whisper-copy p{margin:4px 0 0;color:#f1e4c7;font-size:9px;line-height:1.5}
.whisper-dismiss{position:absolute;right:7px;top:6px;border:0;padding:4px;background:transparent;color:#c7af81;font-size:14px;cursor:pointer}
.whisper-actions{grid-column:2/4;display:flex;gap:8px;align-items:center}
.use-tip,.send-own{display:inline-flex;align-items:center;gap:5px;border-radius:6px;padding:6px 9px;font-size:8px;cursor:pointer}
.use-tip{border:0;background:#e7bd70;color:#2b2418;font-weight:700}
.send-own{color:#decea9;border:1px solid rgba(229,183,104,.25);background:transparent}
.practice-bottom{display:flex;justify-content:space-between;color:#7c8a96;font-size:8px;margin-top:12px}

/* ---- thinking indicator ---- */
.thinking-row{text-align:center;padding:8px 0;color:#9baab8;font-size:9px;font-style:italic}

/* ---- feedback / review screen ---- */
.score-card{display:flex;align-items:center;gap:10px;padding:9px 13px;border:1px solid rgba(178,201,214,.14);border-radius:12px;background:rgba(17,28,45,.75)}
.score-ring{width:42px;height:42px;display:flex;align-items:baseline;justify-content:center;padding-top:10px;border-radius:50%;border:2px solid #44d5bd;box-shadow:inset 0 0 12px rgba(68,213,189,.08)}
.score-ring strong{font-family:Georgia,serif;font-size:15px;font-weight:400}
.score-ring small{font-size:7px;color:#82919f}
.score-card > div:last-child span,.score-card > div:last-child strong{display:block}
.score-card > div:last-child span{color:#82919f;font-size:7px;letter-spacing:.13em}
.score-card > div:last-child strong{color:#e4e9eb;font-size:10px;margin-top:3px}
.review-layout{display:grid;grid-template-columns:1.5fr .8fr;gap:16px}
.review-transcript,.insight-card{border:1px solid rgba(178,201,214,.14);border-radius:13px;background:rgba(17,28,45,.75);padding:16px}
.section-label{display:flex;justify-content:space-between;color:#a9b5bd;font-size:8px;letter-spacing:.13em;font-weight:700}
.section-label > span{color:#758492;font-weight:500}
.review-turn{padding:14px 0;border-bottom:1px solid rgba(178,201,214,.1)}
.review-turn:last-child{border-bottom:0;padding-bottom:2px}
.review-turn-meta{display:flex;align-items:center;gap:8px}
.review-turn-meta strong{font-size:9px}
.turn-number{color:#81909d;font-size:7px;letter-spacing:.1em}
.review-turn > p{color:#c0cbd1;font-size:10px;line-height:1.65;margin:10px 0 0 32px}
.insight-card{background:linear-gradient(145deg,rgba(25,45,54,.75),rgba(17,28,45,.8))}
.insight-icon{width:31px;height:31px;display:grid;place-items:center;color:#67d7c5;background:rgba(68,213,189,.12);border-radius:9px;margin-bottom:16px;font-size:16px}
.insight-card h3{color:#e2e9e9;font-family:Georgia,serif;font-size:19px;line-height:1.3;font-weight:400;margin:11px 0 8px}
.insight-card > p{color:#91a1ad;font-size:9px;line-height:1.7;margin:0 0 18px}

/* ---- summary screen ---- */
.summary-screen{max-width:740px;margin:auto}
.summary-intro{text-align:center}
.summary-spark{margin:0 auto 13px;display:grid;place-items:center;width:43px;height:43px;border-radius:14px;background:rgba(68,213,189,.11);color:#75dccb;font-size:22px}
.summary-intro h1{font-family:Georgia,serif;font-size:42px;font-weight:400;margin:13px 0 0;letter-spacing:-.04em}
.summary-intro h1 span{color:#73d8c7;font-style:italic}
.summary-intro > p{color:#91a1ad;font-size:10px;margin:13px 0 22px}
.stats-row{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.stat-card{padding:13px 14px;border:1px solid rgba(178,201,214,.14);border-radius:11px;background:rgba(17,28,45,.74)}
.stat-card > span{color:#82919e;font-size:7px;letter-spacing:.12em;display:block}
.stat-card > strong{display:block;color:#e9efef;font-family:Georgia,serif;font-size:26px;font-weight:400;margin:6px 0 2px}
.stat-card > strong i{color:#69d8c7;font-style:normal;font-size:15px}
.stat-card > small{color:#82919e;font-size:8px}
.corrections{margin-top:23px;border:1px solid rgba(178,201,214,.14);border-radius:12px;background:rgba(17,28,45,.72);padding:14px 16px 4px}
.correction-row{padding:15px 0;border-bottom:1px solid rgba(178,201,214,.1)}
.correction-row:last-child{border-bottom:0}
.correction-row h3{margin:5px 0 4px;font-size:10px;font-weight:600;color:#dfe7e8}
.correction-row p{margin:0;color:#91a0ac;font-size:8px;line-height:1.6}
.summary-actions{display:flex;justify-content:center;gap:10px;margin-top:18px}
.secondary-button{color:#c9d2d5;background:#172437;border:1px solid rgba(178,201,214,.14);min-height:40px;border-radius:9px;padding:0 18px;display:inline-flex;align-items:center;gap:10px;font-size:9px}
.secondary-button:hover{background:#203146}

/* ---- footer ---- */
.app-footer{height:50px;max-width:1320px;margin:auto;padding:0 42px;position:relative;z-index:1;border-top:1px solid rgba(178,201,214,.09);display:flex;align-items:center;justify-content:space-between;color:#6f7d8b;font-size:8px;letter-spacing:.14em}
.footer-divider{color:#44d5bd;padding:0 4px}

/* ---- responsive ---- */
@media(max-width:760px){
  .topbar{height:64px;padding:0 20px}
  .main-content{width:min(100% - 36px,560px);padding:34px 0 38px}
  .app-footer{padding:0 20px;height:46px}
  .lobby h1{font-size:46px}
  .demo-grid{grid-template-columns:1fr 1fr}
  .transcript-panel{grid-column:1/-1;grid-row:2;min-height:280px}
  .practice-grid{grid-template-columns:1fr;gap:11px}
  .camera-stage{height:210px}
  .review-layout{grid-template-columns:1fr}
  .whisper-panel{position:fixed;z-index:5;bottom:15px;left:50%;transform:translateX(-50%);width:calc(100% - 24px);max-width:540px;margin:0;grid-template-columns:35px 1fr;padding:14px;box-shadow:0 16px 60px rgba(0,0,0,.5)}
  .whisper-actions{grid-column:2}
}
@media(max-width:420px){
  .topbar{padding:0 16px}
  .main-content{width:calc(100% - 30px);padding-top:28px}
  .lobby h1{font-size:41px}
  .people-row{gap:10px}
  .stats-row{gap:6px}
  .summary-actions{flex-direction:column-reverse}
  .summary-actions button{width:100%}
}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{scroll-behavior:auto !important;animation-duration:.01ms !important;transition-duration:.01ms !important}}
</style>
</head>
<body class="app-shell" id="home">
<div class="ambient ambient-one"></div>
<div class="ambient ambient-two"></div>

<!-- Topbar (always visible) -->
<header class="topbar">
  <a class="brand" href="#home" aria-label="Saha AI home">
    <span class="brand-mark">s</span><span>Saha AI</span>
  </a>
  <div class="topbar-center">
    <span class="session-dot"></span> Negotiation practice
  </div>
  <!-- Persistent Napster avatar controls (kept for existing test compat) -->
  <div class="avatar-mini" id="avatar-panel-header">
    <button data-testid="napster-connect" id="napster-connect">Connect Dana</button>
    <button data-testid="napster-disconnect" id="napster-disconnect" hidden>Disconnect</button>
    <span class="avatar-status-badge">
      Avatar: <span data-testid="napster-status" id="napster-status" data-sdk-status="unavailable" data-avatar-ready="false">offline</span>
    </span>
  </div>
</header>

<!-- Persistent napster SDK mount point (always in DOM, visible in header panel) -->
<div id="napster-avatar-wrapper" style="position:absolute;left:-9999px;width:1px;height:1px;overflow:hidden">
  <div data-testid="napster-avatar" id="napster-avatar">
    <p id="avatar-label">Stand-in avatar: no live connection.</p>
  </div>
</div>

<main class="main-content">

<!-- ========= LOBBY ========= -->
<section id="landing" class="lobby screen-enter">
  <p data-testid="mode-label" class="mode-banner">
    <span class="mode-dot"></span> OFFLINE MODE &mdash; deterministic stand-in. No live or paid calls.
  </p>
  <div class="eyebrow"><span class="eyebrow-line"></span> THE CONVERSATION, BEFORE THE CONVERSATION</div>
  <h1>Find your voice.<br><span>Own the moment.</span></h1>
  <p class="lobby-copy">Watch Alex navigate a salary negotiation, then step in and make it yours.</p>
  <div class="people-row">
    <article class="person-card">
      <div class="avatar-frame"><span class="avatar-initials" aria-hidden="true">A</span><span class="avatar-live"><span></span> CANDIDATE</span></div>
      <div class="person-info"><div><h2>Alex</h2><p>Your body-double</p></div><span class="person-number">01</span></div>
    </article>
    <div class="versus-mark">&amp;</div>
    <article class="person-card">
      <div class="avatar-frame" style="background:linear-gradient(145deg,rgba(80,55,120,.4),rgba(30,20,55,.8))"><span class="avatar-initials" style="color:rgba(180,160,230,.4)">D</span><span class="avatar-live"><span></span> HIRING MANAGER</span></div>
      <div class="person-info"><div><h2>Dana</h2><p>Hiring manager</p></div><span class="person-number">02</span></div>
    </article>
  </div>
  <button data-testid="start-demo" id="start-demo" class="primary-button lobby-cta">Watch the demo &#8594;</button>
  <div class="reassurance"><span class="reassurance-dot"></span> Private practice &middot; No pressure &middot; Just progress</div>
</section>

<!-- ========= DEMO ========= -->
<section id="demo" class="demo-screen screen-enter" hidden>
  <div class="screen-heading">
    <div>
      <div class="eyebrow"><span class="eyebrow-line"></span> ROUND 01 <span style="color:#455563">/</span> WATCH MODE</div>
      <h1>See how Alex <span>handles it.</span></h1>
    </div>
    <div class="demo-header-actions">
      <button data-testid="demo-speak-toggle" id="demo-speak-toggle" class="speak-toggle" type="button" aria-pressed="true">Narration on</button>
      <div class="round-chip"><span></span> DEMO IN PROGRESS</div>
    </div>
  </div>
  <p id="demo-mode-note" style="color:#9baab8;font-size:10px;margin:0 0 12px">
    <strong style="color:#7ad5c6">Live Napster avatars: visual only.</strong>
    Audio is browser narration, not Napster speech.
  </p>
  <div class="demo-grid">
    <div class="demo-person">
      <iframe id="alex-avatar-frame" data-testid="alex-avatar-frame" src="/avatar-frame?agent=alex" allow="autoplay; microphone; camera" title="Alex live avatar" style="width:100%;aspect-ratio:.88/1;border:none;border-radius:10px;background:linear-gradient(145deg,rgba(45,80,100,.4),rgba(20,35,55,.8))"></iframe>
      <div class="demo-person-label"><span class="speaker-mark alex-mark">A</span><div><strong>Alex</strong><small>Candidate</small></div></div>
    </div>
    <div class="transcript-panel">
      <div class="transcript-head"><span>THE CONVERSATION</span></div>
      <div class="demo-messages" id="demo-transcript"></div>
    </div>
    <div class="demo-person">
      <iframe id="dana-avatar-frame" data-testid="dana-avatar-frame" src="/avatar-frame?agent=dana" allow="autoplay; microphone; camera" title="Dana live avatar" style="width:100%;aspect-ratio:.88/1;border:none;border-radius:10px;background:linear-gradient(145deg,rgba(80,55,120,.4),rgba(30,20,55,.8))"></iframe>
      <div class="demo-person-label"><span class="speaker-mark dana-mark">D</span><div><strong>Dana</strong><small>Hiring manager</small></div></div>
    </div>
  </div>
  <div id="demo-narration-fallback" hidden style="margin:12px 0;padding:10px 12px;border:1px solid rgba(229,183,104,.35);border-radius:10px;background:rgba(64,54,34,.55);color:#f0d9b5;font-size:11px">
    <p id="demo-narration-fallback-text" style="margin:0 0 8px"></p>
    <div style="display:flex;gap:8px;flex-wrap:wrap">
      <button id="demo-narration-retry" class="finish-button" type="button">Retry narration</button>
      <button id="demo-narration-continue" class="finish-button" type="button">Continue demo</button>
      <button id="demo-narration-skip" class="finish-button" type="button">Skip to practice</button>
    </div>
  </div>
  <div id="demo-cleanup-error" hidden style="margin:12px 0;padding:10px 12px;border:1px solid rgba(229,183,104,.35);border-radius:10px;background:rgba(64,54,34,.55);color:#f0d9b5;font-size:11px">
    <p style="margin:0 0 8px">Could not close the demo avatar sessions. Your demo is still here and practice has not started.</p>
    <button id="demo-cleanup-retry" class="finish-button" type="button">Retry cleanup</button>
  </div>
  <div class="demo-bottom">
    <button class="text-button" id="back-to-lobby">&#8592; Back</button>
    <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
      <button class="text-button" id="skip-demo">Skip demo &#8594;</button>
      <button id="save-evidence-snap" class="finish-button" hidden>Save evidence snapshot</button>
      <button data-testid="take-my-seat" id="take-my-seat" class="primary-button">Take Alex&rsquo;s seat &#8594;</button>
    </div>
  </div>
</section>

<!-- ========= PRACTICE (3-column) ========= -->
<section id="practice" class="practice-screen screen-enter" hidden>
  <div class="screen-heading practice-heading">
    <div>
      <div class="eyebrow"><span class="eyebrow-line"></span> YOUR TURN <span style="color:#455563">/</span> ROUND 01</div>
      <h1>You&rsquo;re up, <span>Alex.</span></h1>
    </div>
    <button class="finish-button" id="finish-practice">End practice &times;</button>
  </div>
  <div id="practice-connect-panel" style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:0 0 12px">
    <button data-testid="practice-connect" id="practice-connect" class="primary-button" type="button">Connect Dana</button>
    <span id="practice-connect-helper" style="color:#9baab8;font-size:10px">Connect Dana to talk to the live avatar.</span>
    <span id="practice-connect-status" role="status" style="color:#82919f;font-size:10px">Dana is not connected</span>
    <button id="practice-connect-retry" class="finish-button" type="button" hidden>Try again</button>
  </div>
  <div class="practice-grid">

    <!-- Left: Dana's avatar -->
    <article data-testid="dana-avatar" class="practice-card" id="dana-col">
      <div class="practice-card-top">
        <div class="participant-title"><span class="speaker-mark dana-mark">D</span><div><strong>Dana</strong><small>Hiring manager</small></div></div>
        <span class="speaking-tag"><span></span> LISTENING</span>
      </div>
      <div class="practice-avatar">
        <div class="avatar-frame avatar-compact" style="background:linear-gradient(145deg,rgba(80,55,120,.4),rgba(30,20,55,.8))">
          <span class="avatar-initials" style="color:rgba(180,160,230,.4)">D</span>
          <span class="avatar-live"><span></span> DANA</span>
          <!-- napster-avatar will be moved here when practice starts -->
        </div>
      </div>
      <div class="caption-box">
        <span class="caption-label">DANA SAYS</span>
        <p id="dana-caption">We&rsquo;re excited to offer you $142,000 base, plus a 10% annual bonus.</p>
      </div>
    </article>

    <!-- Centre: User webcam + input -->
    <article data-testid="user-webcam" class="practice-card" id="user-col">
      <div class="practice-card-top">
        <div class="participant-title"><span class="speaker-mark you-mark">Y</span><div><strong>You</strong><small>Candidate</small></div></div>
        <button class="camera-toggle" id="camera-toggle" aria-label="Toggle camera">&#9654; Camera off</button>
      </div>
      <div class="camera-stage" id="camera-stage">
        <div class="camera-placeholder" id="camera-placeholder">
          <div class="camera-orbit"><span class="camera-initial">Y</span><span class="camera-pulse"></span></div>
          <span>Your space, your pace.</span>
          <small>Camera is optional</small>
        </div>
        <video id="webcam-video" class="camera-video" autoplay muted playsinline hidden></video>
        <span class="camera-label" id="camera-live-label" hidden><span></span> YOU</span>
      </div>
      <p data-testid="mic-denied-fallback" id="mic-denied-fallback" hidden style="color:#f2c4a2;font-size:9px;margin-top:8px">
        Microphone unavailable &mdash; text practice is still available.
      </p>
      <p data-testid="recording-indicator" id="recording-indicator" hidden style="color:#44d5bd;font-size:9px;margin-top:8px">
        &#9679; Recording
      </p>
      <div class="reply-form">
        <label for="practice-input">What would you say to Dana?</label>
        <input data-testid="practice-input" id="practice-input" type="text" autocomplete="off" placeholder="Take a breath. Start wherever feels right&hellip;">
        <div class="reply-actions">
          <span>&#128274; Your words stay yours</span>
          <button data-testid="send-utterance" id="send-utterance" class="send-button">Send &#8594;</button>
        </div>
      </div>
      <p id="live-typed-fallback" hidden style="color:#f2c4a2;font-size:9px;margin-top:8px">
        Live transcript unavailable — type instead.
        <button type="button" id="live-typed-retry" style="font-size:9px;margin-left:6px">Retry sending</button>
      </p>
      <div id="transcript" aria-live="polite" style="margin-top:10px;font-size:11px;max-height:220px;overflow-y:auto"></div>
    </article>

    <!-- Right: Alex body-double -->
    <article data-testid="alex-avatar" class="practice-card reference-card" id="alex-col">
      <div class="practice-card-top">
        <div class="participant-title"><span class="speaker-mark alex-mark">A</span><div><strong>Alex</strong><small>Your reference</small></div></div>
        <span class="reference-tag">REFERENCE</span>
      </div>
      <div class="practice-avatar reference-avatar">
        <div class="avatar-frame avatar-compact"><span class="avatar-initials" aria-hidden="true">A</span><span class="avatar-live"><span></span> ALEX</span></div>
      </div>
      <div class="reference-caption">
        <span class="caption-label">ALEX MIGHT SAY</span>
        <p id="alex-caption">&ldquo;Thank you. Could you share how you arrived at that base range?&rdquo;</p>
      </div>
    </article>

  </div><!-- /practice-grid -->

  <!-- Coach Alex: real-time hints for the practice attempt -->
  <aside id="coach-alex" class="coach-panel" aria-live="polite">
    <div class="coach-panel-head">
      <span class="speaker-mark alex-mark">A</span>
      <div><strong>Coach Alex</strong><small>Real-time tips</small></div>
    </div>
    <div id="coach-hints" class="coach-hints">
      <p class="coach-placeholder" id="coach-placeholder">Alex is watching&hellip;</p>
    </div>
  </aside>

  <!-- Coach whisper panel -->
  <aside id="whisper-panel" class="whisper-panel" hidden aria-live="polite">
    <div class="whisper-icon">&#10024;</div>
    <div class="whisper-copy">
      <span>YOUR COACH, QUIETLY</span>
      <p id="whisper-text"></p>
    </div>
    <button class="whisper-dismiss" id="whisper-dismiss" aria-label="Dismiss coaching tip">&times;</button>
    <div class="whisper-actions">
      <button class="use-tip" id="whisper-use">&#10003; Use this</button>
      <button class="send-own" id="whisper-send-mine">Send mine</button>
    </div>
  </aside>

  <div class="practice-bottom">
    <span><span class="session-dot"></span> Practice is private</span>
    <span id="turn-count">0 responses</span>
  </div>

</section>

<!-- ========= DEBRIEF (Stage 15) ========= -->
<section id="debrief" class="review-screen screen-enter" hidden>
  <div data-testid="debrief-view" id="debrief-view" class="debrief-card">
    <div class="eyebrow"><span class="eyebrow-line"></span> SESSION COMPLETE</div>
    <h1>Alex&rsquo;s Debrief</h1>
    <p id="debrief-summary"></p>
    <h2>Strengths</h2>
    <ul id="debrief-strengths"></ul>
    <h2>Areas to improve</h2>
    <ul id="debrief-improvements"></ul>
    <h2>Scripts to try next time</h2>
    <ol id="debrief-scripts"></ol>
    <div class="demo-bottom" style="margin-top:18px">
      <span></span>
      <button data-testid="practice-again" id="practice-again" class="primary-button">Practice again &#8594;</button>
    </div>
  </div>
</section>

<!-- ========= FEEDBACK ========= -->
<section id="feedback" class="review-screen screen-enter" hidden>
  <div class="screen-heading">
    <div>
      <div class="eyebrow"><span class="eyebrow-line"></span> SESSION COMPLETE</div>
      <h1>A moment to <span>reflect.</span></h1>
    </div>
    <div class="score-card">
      <div class="score-ring"><strong id="score-num">—</strong><small>/100</small></div>
      <div><span>NEGOTIATION</span><strong>Confidence</strong></div>
    </div>
  </div>
  <p data-testid="feedback-score" id="feedback-score" style="color:#9baab8;font-size:9px;margin-bottom:12px"></p>
  <div class="review-layout">
    <div class="review-transcript">
      <div class="section-label">YOUR CONVERSATION</div>
      <ul id="evidence" style="padding-left:1rem;margin-top:12px;font-size:10px;color:#c0cbd1;line-height:1.7"></ul>
    </div>
    <aside class="insight-card">
      <div class="insight-icon">&#10024;</div>
      <div class="section-label">A THOUGHT TO TAKE WITH YOU</div>
      <h3>You made room for a real conversation.</h3>
      <p>Curiosity is a powerful opening move. Next time, try pairing it with a clear, confident anchor.</p>
    </aside>
  </div>
  <div class="demo-bottom" style="margin-top:16px">
    <button data-testid="retry-button" id="retry-button" class="text-button">&#8592; Retry</button>
    <button id="go-summary" class="primary-button">See coach summary &#8594;</button>
  </div>
</section>

<!-- ========= SUMMARY ========= -->
<section id="summary" class="summary-screen screen-enter" hidden>
  <div class="summary-intro">
    <div class="summary-spark">&#10024;</div>
    <div class="eyebrow"><span class="eyebrow-line"></span> YOUR COACH SUMMARY</div>
    <h1>Little shifts.<br><span>Big difference.</span></h1>
    <p>Every practice is a step toward the conversation you want to have.</p>
  </div>
  <div class="stats-row">
    <div class="stat-card"><span>WHISPERS SHOWN</span><strong id="stat-shown">—</strong><small>Gentle nudges</small></div>
    <div class="stat-card"><span>ACCEPTED</span><strong id="stat-accepted">—</strong><small>Ideas you made yours</small></div>
    <div class="stat-card"><span>ACCEPTANCE RATE</span><strong id="stat-rate">—<i>%</i></strong><small>There&rsquo;s no wrong number</small></div>
  </div>
  <div class="corrections" id="corrections-list">
    <div class="section-label">KEY CORRECTIONS</div>
  </div>
  <div class="summary-actions">
    <button data-testid="retry-button" id="retry-button-summary" class="secondary-button">&#8635; Retry</button>
    <button id="start-over" class="primary-button">Start over &#8594;</button>
  </div>
</section>

<!-- Persistent bottom bar (always in DOM) -->
<div style="text-align:center;padding:8px 0">
  <p data-testid="thinking-indicator" id="thinking-indicator" hidden class="thinking-row">Dana is thinking&hellip;</p>
  <p id="status" role="status" style="font-size:9px;color:#82919f;min-height:1.2em"></p>
</div>

</main>

<div style="max-width:1120px;margin:0 auto;padding:0 32px">
  <div style="display:flex;justify-content:space-between;align-items:center;border-top:1px solid rgba(178,201,214,.09);padding:12px 0;font-size:8px;color:#6f7d8b;letter-spacing:.12em">
    <span>SAHA AI <span class="footer-divider">&middot;</span> A PRACTICE SPACE</span>
    <div>
      <button data-testid="end-and-delete" id="end-and-delete" style="font-size:8px;padding:5px 9px;border-radius:5px;border:1px solid rgba(178,201,214,.14);background:transparent;color:#82919f;cursor:pointer">End &amp; delete session</button>
      <span data-testid="cleanup-status" id="cleanup-status" hidden style="font-size:8px;color:#9baab8;margin-left:8px"></span>
    </div>
  </div>
</div>

<script>
"use strict";
const DEMO_PROVISIONED = __DEMO_PROVISIONED_JSON__;
let sid = null;
let avatarConnectionId = null;
let avatarInstance = null;
let avatarStream = null;
let cameraStream = null;
let cameraOn = false;
let whisperPending = null;    // {text, suggestion} waiting for user action
let prevAccepted = false;     // was the last whisper suggestion accepted?
let turnCount = 0;
// Live practice transcript state (typed/spoken reconciliation).
let livePracticeRows = [];
let livePracticeUserItems = new Set();
let livePracticeAssistantItems = new Set();
let livePracticeUserProcessing = new Set();
let livePracticeAssistantProcessing = new Set();
let livePracticePending = null;
let livePracticeBusy = false;
let livePracticeLocalSeq = 0;
let livePracticeBufferedAssistant = null;
let liveSpeechTimer = null;
let liveTurnUserFinal = false;
let liveTurnUserPersisted = false;
let liveTurnUserPromise = null;
const $ = (id) => document.getElementById(id);

// ---- screen management ----
const SCREENS = ["landing", "demo", "practice", "debrief", "feedback", "summary"];
function show(name) {
  SCREENS.forEach((s) => { $(s).hidden = (s !== name); });
  $("actions-bar").hidden = !(name === "practice" || name === "feedback" || name === "summary");
  if (name === "practice") requestPracticeCamera();
}

// Stage 15: ask for the camera only when practice mounts; denial hides the stage.
function requestPracticeCamera() {
  if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
    const stage = document.getElementById("camera-stage");
    if (stage) stage.style.display = "none";
    return;
  }
  navigator.mediaDevices.getUserMedia({ video: true, audio: false })
    .then((stream) => {
      const el = document.getElementById("camera-feed") || document.getElementById("webcam-video");
      if (el) { el.srcObject = stream; el.play(); }
    })
    .catch(() => {
      const stage = document.getElementById("camera-stage");
      if (stage) stage.style.display = "none";
    });
}

function setStatus(text) { $("status").textContent = text; }
function setThinking(on) { $("thinking-indicator").hidden = !on; }
function setTurnCount(n) { turnCount = n; $("turn-count").textContent = n + " response" + (n === 1 ? "" : "s"); }

// ---- avatar helpers ----
function setAvatarStatus(text, sdkStatus, avatarReady) {
  const el = $("napster-status");
  el.textContent = text;
  el.setAttribute("data-sdk-status", sdkStatus);
  el.setAttribute("data-avatar-ready", avatarReady ? "true" : "false");
  $("napster-disconnect").hidden = (text === "disconnected" || text === "offline");
}
function setAvatarLabel(text) {
  const lbl = $("avatar-label");
  if (lbl) lbl.textContent = text;
}

// ---- API ----
async function api(method, path, body) {
  const opts = { method: method, headers: {} };
  if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch("/api/rehearsal" + path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || ("HTTP " + res.status));
    err.status = res.status;
    throw err;
  }
  return data;
}

let sessionPromise = null;
async function ensureSession() {
  if (sid !== null) return sid;
  if (sessionPromise === null) {
    sessionPromise = api("POST", "/sessions", {}).then((created) => {
      sid = created.session_id;
      resetLivePracticeState();
      return sid;
    }).finally(() => { sessionPromise = null; });
  }
  return sessionPromise;
}

// ---- SDK ----
const SDK_URL = "/vendor/napster-companion-api/2.0.0/bundle.js";
const SDK_SHA256 = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f";
const SDK_GLOBAL = "napsterCompanionApiSDK";

async function loadSdk() {
  if (window[SDK_GLOBAL]) return window[SDK_GLOBAL];
  const res = await fetch(SDK_URL, { cache: "no-store" });
  if (!res.ok) throw new Error("SDK bundle not available (HTTP " + res.status + ")");
  const bytes = await res.arrayBuffer();
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const hex = Array.from(digest, (b) => b.toString(16).padStart(2, "0")).join("");
  if (hex !== SDK_SHA256) throw new Error("SDK integrity check failed");
  const url = URL.createObjectURL(new Blob([bytes], { type: "text/javascript" }));
  try {
    await new Promise((ok, fail) => {
      const s = document.createElement("script");
      s.src = url; s.onload = ok;
      s.onerror = () => fail(new Error("SDK script failed to load"));
      document.head.appendChild(s);
    });
  } finally { URL.revokeObjectURL(url); }
  if (!window[SDK_GLOBAL]) throw new Error("SDK global missing");
  return window[SDK_GLOBAL];
}

function fallbackLabel() {
  return "Stand-in avatar (offline fallback). No live avatar is connected.";
}

async function getAvatarToken() {
  const conn = await api("POST", "/sessions/" + sid + "/napster-session", { channel_type: "webrtc", avatar: "dana", purpose: "practice" });
  avatarConnectionId = conn.connection_id;
  return conn.token;
}

let practiceConnectInFlight = false;

function setPracticeConnectStatus(text) {
  const el = $("practice-connect-status");
  if (el) el.textContent = text;
}

function practiceConnectConnecting() {
  setPracticeConnectStatus("Connecting Dana…");
  const cta = $("practice-connect");
  if (cta) { cta.hidden = false; cta.disabled = true; }
  const legacy = $("napster-connect");
  if (legacy) legacy.disabled = true;
  const retry = $("practice-connect-retry");
  if (retry) retry.hidden = true;
}

function practiceConnectReady() {
  practiceConnectInFlight = false;
  setPracticeConnectStatus("Dana connected");
  const cta = $("practice-connect");
  if (cta) { cta.hidden = true; cta.disabled = true; }
  const legacy = $("napster-connect");
  if (legacy) { legacy.hidden = true; legacy.disabled = true; }
  const retry = $("practice-connect-retry");
  if (retry) retry.hidden = true;
  $("practice-input").disabled = false;
  $("send-utterance").disabled = false;
}

function practiceConnectFailed() {
  practiceConnectInFlight = false;
  setPracticeConnectStatus("Dana is not connected");
  const cta = $("practice-connect");
  if (cta) { cta.hidden = true; cta.disabled = false; }
  const legacy = $("napster-connect");
  if (legacy) { legacy.hidden = false; legacy.disabled = false; }
  const retry = $("practice-connect-retry");
  if (retry) retry.hidden = false;
}

async function startPracticeConnect() {
  if (practiceConnectInFlight) return false;
  practiceConnectInFlight = true;
  practiceConnectConnecting();
  setAvatarStatus("connecting", "connecting", false);
  setAvatarLabel("Connecting live avatar...");
  try {
    await ensureSession();
    resetLivePracticeState();
    await seedLivePracticeFromSnapshot();
    // The click is the user's explicit opt-in. Grant the two consent scopes the
    // avatar/vendor path requires before requesting a live connection.
    await api("POST", "/sessions/" + sid + "/consent", { schema: "sah.consent.v1", scope: "rehearsal", granted: true });
    await api("POST", "/sessions/" + sid + "/consent", { schema: "sah.consent.v1", scope: "avatar", granted: true });
    const SDK = await loadSdk();
    if (typeof SDK.init !== "function") throw new Error("SDK exposes no init()");
    avatarInstance = await SDK.init(getAvatarToken, {
      layout: { type: "inline", mountContainer: $("napster-avatar") },
      style: { view: "rectangle", accentColor: "#44d5bd" },
      onAvatarReady: (isReady) => {
        window.__napsterAvatarReady = isReady;
        const statusEl = $("napster-status");
        statusEl.setAttribute("data-avatar-ready", isReady === true ? "true" : "false");
        if (isReady === true) {
          window.__napsterSdkStatus = "readyVideo";
          statusEl.setAttribute("data-sdk-status", "readyVideo");
          setAvatarStatus("connected", "readyVideo", true);
          setAvatarLabel("Live Napster avatar connected.");
          practiceConnectReady();
        } else {
          setAvatarStatus("disconnected", "unavailable", false);
          practiceConnectFailed();
        }
      },
      onSessionStatusChange: (status) => {
        const s = String(status && status.status ? status.status : status);
        if (window.__napsterSdkStatus !== "readyVideo") { window.__napsterSdkStatus = s; }
        const statusEl = $("napster-status");
        if (window.__napsterSdkStatus !== "readyVideo") { statusEl.setAttribute("data-sdk-status", s); }
        if (s && s !== "readyVideo" && s !== "readyAudio") { setAvatarStatus("connecting", s, false); }
      },
      onData: (evt) => handlePracticeData(evt),
      onError: (err) => {
        setAvatarStatus("offline fallback", "unavailable", false);
        setAvatarLabel(fallbackLabel());
        window.__napsterAvatarReady = false;
        practiceConnectFailed();
      },
    });
  } catch (e) {
    setAvatarStatus("offline fallback", "unavailable", false);
    setAvatarLabel(fallbackLabel());
    window.__napsterAvatarReady = false;
    practiceConnectFailed();
  }
  return true;
}

$("napster-connect").addEventListener("click", () => { startPracticeConnect(); });
$("practice-connect") && $("practice-connect").addEventListener("click", () => { startPracticeConnect(); });
$("practice-connect-retry") && $("practice-connect-retry").addEventListener("click", () => { startPracticeConnect(); });

$("napster-disconnect").addEventListener("click", async () => {
  try {
    if (sid !== null) await api("DELETE", "/sessions/" + sid + "/napster-session");
  } catch (e) {
    setStatus("Cleanup failed: " + e.message + ". Retry disconnect.");
    return;
  }
  try { if (avatarInstance && typeof avatarInstance.destroy === "function") avatarInstance.destroy(); } catch (e) {}
  avatarInstance = null;
  const slot = $("napster-avatar");
  slot.querySelectorAll("video,audio").forEach((el) => {
    const s = el.srcObject;
    if (s && s.getTracks) s.getTracks().forEach((t) => t.stop());
    el.srcObject = null;
  });
  if (avatarStream) { avatarStream.getTracks().forEach((t) => t.stop()); avatarStream = null; }
  slot.innerHTML = "";
  const lbl = document.createElement("p");
  lbl.id = "avatar-label";
  lbl.textContent = "Stand-in avatar: no live connection.";
  slot.appendChild(lbl);
  avatarConnectionId = null;
  window.__napsterSdkStatus = "unavailable";
  window.__napsterAvatarReady = false;
  setAvatarStatus("disconnected", "unavailable", false);
  practiceConnectFailed();
});

// ---- Demo flow ----
// Stage 8: 6 scripted Alex turns for the live demo conversation
const DEMO_TURNS = [
  "Hi Dana, I'm really excited about this role. I was expecting something in the range of $145,000 — does that work for the team?",
  "I appreciate you saying that. Can I ask what's most important to you in reaching an agreement today?",
  "That's helpful context. I want to make sure this works for both of us — what does the budget look like on your end?",
  "I understand there's a ceiling. Given that, I'm flexible on structure — would a sign-on bonus help bridge the gap?",
  "That sounds like it could work. If we landed at $138,000 base plus a $10,000 sign-on, would that clear the threshold for you?",
  "Great — I think we have a deal. Thanks for working through this with me, Dana.",
];

// Stage 12: Dana's scripted replies, paired one-to-one with DEMO_TURNS.
// The demo session stays in 'demo' state, so /practice answers 409; the demo
// must not depend on that call for Dana's line.
const DANA_DEMO_REPLIES = [
  "Thanks, I appreciate your enthusiasm. We were thinking closer to $138,000 — would that work for you?",
  "What matters most to me is finding someone who can contribute quickly and stay long-term.",
  "Our budget ceiling is $138,000 base. I do have some flexibility on the structure if that helps.",
  "A sign-on bonus is something I could explore. What figure were you thinking?",
  "That structure — $138,000 base plus a $10,000 sign-on — works for me. Let me confirm with HR.",
  "Likewise. I think this will be a great fit. Welcome aboard, Alex.",
];
let demoMessages = []; // live transcript entries {who, text} built during demo loop
let demoRunning = false;

// ---- Demo narration (browser SpeechSynthesis only) ----
// The Napster iframes are visual faces; they never receive speech commands.
const DEMO_GAP_MS = 650;
const demoSpeakToggle = $("demo-speak-toggle");
let demoSpeakEnabled = true;
let demoTimer = null;
let demoGapTimer = null;
let demoLines = [];
let demoIndex = 0;
let demoSpokenIndex = -1;
let demoToken = 0;
let demoStarted = false;
let demoSpeechSettle = null;
let demoPausedReason = "";
const demoDisconnectSeen = { alex: false, dana: false };
let demoDisconnectWaiters = [];

// ---- Stage 16g: Puppeteer talk serialization (demo-provisioned only) ----
// Each scripted line is one SDK `talk` command in the owning iframe. The parent
// reveals on matching `started`, completes only on matching `ended`, and pauses
// on any provider failure or missing event.
let demoTalkActive = null;
let demoTalkResolve = null;
let demoTalkStartTimer = null;
let demoTalkEndTimer = null;
const demoTalkAttempts = {};

function clearTalkTimers() {
  if (demoTalkStartTimer !== null) {
    clearTimeout(demoTalkStartTimer);
    demoTalkStartTimer = null;
  }
  if (demoTalkEndTimer !== null) {
    clearTimeout(demoTalkEndTimer);
    demoTalkEndTimer = null;
  }
}

function settleTalk(outcome) {
  clearTalkTimers();
  demoTalkActive = null;
  const resolve = demoTalkResolve;
  demoTalkResolve = null;
  if (resolve) resolve(outcome);
}

function talkIdFor(index) {
  const line = demoLines[index];
  const agent = line && line.who ? line.who.toLowerCase() : "line";
  const attempt = demoTalkAttempts[index] || 0;
  const base = "demo-talk-" + index + "-" + agent;
  return attempt === 0 ? base : base + "-r" + attempt;
}

function revealDemoLine(index) {
  const line = demoLines[index];
  if (!line || line.revealed) return;
  line.revealed = true;
  demoMessages.push({ who: line.who, text: line.text });
  renderDemoTranscript();
}

function issueTalk(index) {
  const line = demoLines[index];
  const agent = line.who.toLowerCase();
  const talkId = talkIdFor(index);
  clearTalkTimers();
  demoTalkActive = { index, agent, talkId, started: false };
  return new Promise((resolve) => {
    demoTalkResolve = resolve;
    postToAvatarFrame(agent + "-avatar-frame", {
      type: "talk",
      talkId: talkId,
      text: line.text,
      split: false,
    });
    demoTalkStartTimer = setTimeout(() => {
      demoTalkStartTimer = null;
      if (demoTalkActive && demoTalkActive.index === index) {
        settleTalk("missing_start");
      }
    }, 6000);
  });
}

function speechSynth() {
  try { return window.speechSynthesis || null; } catch (e) { return null; }
}

function speechAvailable() {
  try {
    return Boolean(speechSynth()) && typeof window.SpeechSynthesisUtterance === "function";
  } catch (e) { return false; }
}

function updateSpeakToggle() {
  if (!demoSpeakToggle) return;
  demoSpeakToggle.textContent = demoSpeakEnabled ? "Narration on" : "Narration off";
  demoSpeakToggle.setAttribute("aria-pressed", demoSpeakEnabled ? "true" : "false");
}

function cancelSpeech() {
  const synth = speechSynth();
  if (synth && typeof synth.cancel === "function") {
    try { synth.cancel(); } catch (e) { /* ignore */ }
  }
}

function abortSpeech() {
  cancelSpeech();
  if (demoSpeechSettle) {
    const settle = demoSpeechSettle;
    demoSpeechSettle = null;
    settle("cancelled");
  }
}

function stopDemoNarration() {
  abortSpeech();
}

function clearDemoGap() {
  if (demoGapTimer !== null) {
    clearTimeout(demoGapTimer);
    demoGapTimer = null;
  }
}

function stopDemoFlow() {
  demoRunning = false;
  demoToken += 1;
  stopDemoNarration();
  clearDemoGap();
  if (demoTimer !== null) {
    clearInterval(demoTimer);
    demoTimer = null;
  }
}

function demoGap() {
  return new Promise((resolve) => {
    demoGapTimer = setTimeout(() => {
      demoGapTimer = null;
      resolve();
    }, DEMO_GAP_MS);
  });
}

function speakOneLine(text) {
  return new Promise((resolve) => {
    if (!speechAvailable()) { resolve("unsupported"); return; }
    let settled = false;
    let utterance;
    const settle = (outcome) => {
      if (settled) return;
      settled = true;
      demoSpeechSettle = null;
      resolve(outcome);
    };
    demoSpeechSettle = settle;
    try {
      utterance = new window.SpeechSynthesisUtterance(text);
    } catch (e) {
      settle("error");
      return;
    }
    utterance.onend = () => settle("ended");
    utterance.onerror = () => settle("error");
    try {
      speechSynth().speak(utterance);
    } catch (e) {
      settle("error");
    }
  });
}

function showNarrationFallback(reason) {
  demoRunning = false;
  demoPausedReason = reason;
  const box = $("demo-narration-fallback");
  const copy = $("demo-narration-fallback-text");
  if (copy) {
    copy.textContent = reason === "unsupported"
      ? "Browser narration is unavailable in this browser. Continue manually, retry, or skip to practice. No Napster voice is speaking."
      : "Browser narration failed while speaking this line. Retry this line, continue the demo, or skip to practice. No Napster voice is speaking.";
  }
  if (box) box.hidden = false;
  setStatus("Browser narration needs your choice: retry, continue, or skip.");
}

function hideNarrationFallback() {
  const box = $("demo-narration-fallback");
  if (box) box.hidden = true;
}

function showPausedFallback() {
  demoRunning = false;
  demoPausedReason = "paused";
  const box = $("demo-narration-fallback");
  const copy = $("demo-narration-fallback-text");
  if (copy) {
    copy.textContent = "Browser narration is paused. Turn narration on, retry this line, or skip to practice. No Napster voice is speaking.";
  }
  if (box) box.hidden = false;
  setStatus("Browser narration paused. Resume when you are ready.");
}

function showAvatarFallback() {
  demoRunning = false;
  demoPausedReason = "avatars";
  const box = $("demo-narration-fallback");
  const copy = $("demo-narration-fallback-text");
  if (copy) {
    copy.textContent = "The live avatar faces did not become ready, so no line was narrated. Retry, continue with browser narration only, or skip to practice.";
  }
  if (box) box.hidden = false;
  setStatus("Live avatars did not become ready. Choose retry, continue, or skip.");
}

function waitForDemoAvatarsReady(timeoutMs) {
  if (demoAvatarReady.alex && demoAvatarReady.dana) return Promise.resolve(true);
  return new Promise((resolve) => {
    const t = setInterval(() => {
      if (demoAvatarReady.alex && demoAvatarReady.dana) {
        clearInterval(t);
        clearTimeout(to);
        resolve(true);
      }
    }, 200);
    const to = setTimeout(() => {
      clearInterval(t);
      resolve(false);
    }, timeoutMs);
  });
}

async function beginDemoAfterAvatarReady() {
  demoRunning = true;
  demoPausedReason = "";
  hideNarrationFallback();
  setStatus("Connecting live avatars…");
  const ready = await waitForDemoAvatarsReady(15000);
  if (!demoRunning) return;
  if (!ready) {
    demoStarted = false;
    showAvatarFallback();
    return;
  }
  demoStarted = true;
  if (DEMO_PROVISIONED) {
    setStatus("Demo in progress — live Napster voices.");
    runPuppeteerDemoFrom(0);
    return;
  }
  setStatus("Demo in progress — browser narration.");
  runDemoFrom(0);
}

function pausePuppeteerTalk(outcome) {
  demoRunning = false;
  demoPausedReason = "talk";
  let reason = "The live avatar reported an error while speaking this line.";
  if (outcome === "canceled") {
    reason = "The live avatar canceled this line.";
  } else if (outcome === "missing_start") {
    reason = "The live avatar never confirmed this line started.";
  } else if (outcome === "missing_end") {
    reason = "The live avatar never confirmed this line finished.";
  }
  const box = $("demo-narration-fallback");
  const copy = $("demo-narration-fallback-text");
  if (copy) {
    copy.textContent = reason + " Retry this line, continue the demo, or skip to practice. No further line will start until you choose.";
  }
  if (box) box.hidden = false;
  setStatus("Live avatar needs your choice: retry, continue, or skip.");
}

async function runPuppeteerDemoFrom(startIndex) {
  demoRunning = true;
  demoPausedReason = "";
  hideNarrationFallback();
  for (let i = startIndex; i < demoLines.length; i++) {
    if (!demoRunning) return;
    demoIndex = i;
    const outcome = await issueTalk(i);
    if (!demoRunning) return;
    if (outcome === "ended") {
      if (i < demoLines.length - 1) {
        await demoGap();
        if (!demoRunning) return;
      }
      continue;
    }
    pausePuppeteerTalk(outcome);
    return;
  }
  demoRunning = false;
  setStatus("Demo complete. Take your seat to practise.");
  const snapBtn = $("save-evidence-snap");
  if (snapBtn) snapBtn.hidden = false;
}

async function runDemoFrom(startIndex) {
  if (!demoSpeakEnabled) { showPausedFallback(); return; }
  demoToken += 1;
  const token = demoToken;
  demoRunning = true;
  demoPausedReason = "";
  hideNarrationFallback();
  for (let i = startIndex; i < demoLines.length; i++) {
    if (!demoRunning || token !== demoToken) return;
    demoIndex = i;
    const line = demoLines[i];
    if (!line.revealed) {
      line.revealed = true;
      demoMessages.push({ who: line.who, text: line.text });
      renderDemoTranscript();
    }
    if (!speechAvailable()) { showNarrationFallback("unsupported"); return; }
    const outcome = await speakOneLine(line.text);
    if (!demoRunning || token !== demoToken) return;
    if (outcome === "error") { showNarrationFallback("error"); return; }
    demoSpokenIndex = i;
    if (i < demoLines.length - 1) {
      await demoGap();
      if (!demoRunning || token !== demoToken) return;
    }
  }
  demoRunning = false;
  setStatus("Demo complete. Take your seat to practise.");
  const snapBtn = $("save-evidence-snap");
  if (snapBtn) snapBtn.hidden = false;
}

if (demoSpeakToggle) {
  demoSpeakToggle.addEventListener("click", () => {
    demoSpeakEnabled = !demoSpeakEnabled;
    updateSpeakToggle();
    if (!demoSpeakEnabled) {
      demoToken += 1;
      demoRunning = false;
      abortSpeech();
      clearDemoGap();
      showPausedFallback();
      return;
    }
    hideNarrationFallback();
    if (demoPausedReason === "avatars") {
      connectDemoAvatars();
      beginDemoAfterAvatarReady();
    } else if (demoPausedReason === "paused" || demoPausedReason === "narration" ||
               demoPausedReason === "error" || demoPausedReason === "unsupported") {
      if (demoStarted) {
        const resumeIndex = (demoSpokenIndex === demoIndex)
          ? Math.min(demoIndex + 1, demoLines.length - 1)
          : demoIndex;
        runDemoFrom(resumeIndex);
      } else {
        beginDemoAfterAvatarReady();
      }
    }
  });
}
updateSpeakToggle();

$("demo-narration-retry") && $("demo-narration-retry").addEventListener("click", () => {
  if (demoRunning) return;
  if (demoPausedReason === "avatars") {
    connectDemoAvatars();
    beginDemoAfterAvatarReady();
    return;
  }
  if (demoPausedReason === "talk") {
    demoTalkAttempts[demoIndex] = (demoTalkAttempts[demoIndex] || 0) + 1;
    runPuppeteerDemoFrom(demoIndex);
    return;
  }
  runDemoFrom(demoIndex);
});

$("demo-narration-continue") && $("demo-narration-continue").addEventListener("click", () => {
  if (demoRunning) return;
  if (demoPausedReason === "avatars") {
    runDemoFrom(demoIndex);
    return;
  }
  if (demoPausedReason === "talk") {
    if (demoIndex >= demoLines.length - 1) {
      demoRunning = false;
      hideNarrationFallback();
      setStatus("Demo complete. Take your seat to practise.");
      return;
    }
    runPuppeteerDemoFrom(demoIndex + 1);
    return;
  }
  const next = Math.min(demoIndex + 1, demoLines.length - 1);
  runDemoFrom(next);
});

$("demo-narration-skip") && $("demo-narration-skip").addEventListener("click", () => {
  stopDemoFlow();
  hideNarrationFallback();
  setStatus("Demo skipped. Take your seat to practise.");
});

function renderDemoTranscript() {
  const box = $("demo-transcript");
  box.innerHTML = "";
  demoMessages.forEach((m) => {
    const row = document.createElement("div");
    row.className = "message-row" + (m.who === "Dana" ? " message-right" : "");
    const mark = document.createElement("span");
    mark.className = "speaker-mark " + (m.who === "Alex" ? "alex-mark" : "dana-mark");
    mark.textContent = m.who[0];
    const content = document.createElement("div");
    content.className = "message-content";
    const name = document.createElement("span");
    name.className = "message-name";
    name.textContent = m.who;
    const bubble = document.createElement("div");
    bubble.className = "bubble " + (m.who === "Alex" ? "bubble-alex" : "bubble-dana");
    bubble.textContent = m.text;
    content.appendChild(name);
    content.appendChild(bubble);
    row.appendChild(mark);
    row.appendChild(content);
    box.appendChild(row);
    box.scrollTop = box.scrollHeight;
  });
}

// ---- Napster avatar sendCommand helper (Stage 8) ----
function avatarSendCommand(text) {
  try {
    if (avatarInstance && typeof avatarInstance.sendCommand === "function") {
      avatarInstance.sendCommand({
        type: "send_message",
        data: {
          role: "system",
          text: text,
          trigger_response: false,
          delay: false,
        },
      });
    }
  } catch (e) { /* silently ignore — Napster may not be connected */ }
}

// ---- Stage 11: two-avatar demo frames ----
// Each demo avatar lives in its own iframe so the single-widget Napster SDK
// gets a separate window global. The parent speaks through postMessage only.
function avatarFrame(id) {
  return document.getElementById(id);
}

function postToAvatarFrame(id, message) {
  const frame = avatarFrame(id);
  if (frame && frame.contentWindow) {
    frame.contentWindow.postMessage(message, window.location.origin);
  }
}

// Stage 11 source-contract compatibility only. The deterministic demo must not
// call this: the Napster faces are visual-only and browser narration owns audio.
function legacyFrameSpeakMessage(text) {
  return { type: "speak", text: text };
}

function connectDemoAvatars() {
  if (sid === null) return;
  const sessionMessage = { type: "session", sessionId: sid };
  ["alex-avatar-frame", "dana-avatar-frame"].forEach((id) => {
    const frame = avatarFrame(id);
    if (frame) {
      frame.addEventListener("load", () => {
        if (sid !== null) postToAvatarFrame(id, { type: "session", sessionId: sid });
      });
    }
    postToAvatarFrame(id, sessionMessage);
  });
}

const demoAvatarReady = { alex: false, dana: false };

function markDemoAvatarReady(agent) {
  if (agent !== "alex" && agent !== "dana") return;
  demoAvatarReady[agent] = true;
  const frame = avatarFrame(agent + "-avatar-frame");
  if (frame) frame.setAttribute("data-avatar-ready", "true");
}

window.addEventListener("message", (event) => {
  if (event.origin !== window.location.origin) return;
  const alexFrame = avatarFrame("alex-avatar-frame");
  const danaFrame = avatarFrame("dana-avatar-frame");
  const fromKnownFrame =
    (alexFrame && event.source === alexFrame.contentWindow) ||
    (danaFrame && event.source === danaFrame.contentWindow);
  if (!fromKnownFrame) return;
  const msg = event.data || {};
  if (msg.type === "avatar-disconnected") {
    if (msg.agent === "alex" || msg.agent === "dana") {
      demoDisconnectSeen[msg.agent] = true;
      if (demoDisconnectSeen.alex && demoDisconnectSeen.dana) {
        demoDisconnectWaiters.splice(0).forEach((resolve) => resolve(true));
      }
    }
    return;
  }
  if (msg.type === "talk_state_changed") {
    handleDemoTalkState(msg);
    return;
  }
  if (msg.type === "talk_error") {
    if (demoTalkActive && msg.agent === demoTalkActive.agent) {
      settleTalk("error");
    }
    return;
  }
  if (msg.type === "frame-ready" && sid !== null) {
    postToAvatarFrame(msg.agent + "-avatar-frame", { type: "session", sessionId: sid });
  } else if (msg.type === "ready") {
    markDemoAvatarReady(msg.agent);
  }
});

function handleDemoTalkState(msg) {
  const active = demoTalkActive;
  if (!active) return;
  if (msg.agent !== active.agent || msg.talk_id !== active.talkId) return;
  const state = String(msg.state || "");
  if (state === "started") {
    if (active.started) return;
    active.started = true;
    if (demoTalkStartTimer !== null) {
      clearTimeout(demoTalkStartTimer);
      demoTalkStartTimer = null;
    }
    revealDemoLine(active.index);
    demoTalkEndTimer = setTimeout(() => {
      demoTalkEndTimer = null;
      if (demoTalkActive === active) settleTalk("missing_end");
    }, 11500);
  } else if (state === "ended") {
    if (!active.started) {
      settleTalk("missing_start");
      return;
    }
    settleTalk("ended");
  } else if (state === "canceled") {
    settleTalk("canceled");
  }
}

function waitForDemoDisconnects(timeoutMs) {
  if (demoDisconnectSeen.alex && demoDisconnectSeen.dana) return Promise.resolve(true);
  return new Promise((resolve) => {
    const timer = setTimeout(() => resolve(false), timeoutMs);
    demoDisconnectWaiters.push(() => {
      clearTimeout(timer);
      resolve(true);
    });
  });
}

function requestDemoAvatarDisconnect() {
  demoDisconnectSeen.alex = false;
  demoDisconnectSeen.dana = false;
  postToAvatarFrame("alex-avatar-frame", { type: "disconnect" });
  postToAvatarFrame("dana-avatar-frame", { type: "disconnect" });
}

$("start-demo").addEventListener("click", async () => {
  try {
    await ensureSession();
    stopDemoFlow();
    demoAvatarReady.alex = false;
    demoAvatarReady.dana = false;
    connectDemoAvatars();
    demoLines = [];
    for (let i = 0; i < DEMO_TURNS.length; i++) {
      demoLines.push({ who: "Alex", text: DEMO_TURNS[i], revealed: false });
      demoLines.push({ who: "Dana", text: DANA_DEMO_REPLIES[i], revealed: false });
    }
    demoIndex = 0;
    demoSpokenIndex = -1;
    demoStarted = false;
    clearTalkTimers();
    demoTalkActive = null;
    demoTalkResolve = null;
    Object.keys(demoTalkAttempts).forEach((key) => { delete demoTalkAttempts[key]; });
    demoMessages = [];
    renderDemoTranscript();
    hideNarrationFallback();
    $("demo-cleanup-error").hidden = true;
    demoRunning = true;
    show("demo");
    await beginDemoAfterAvatarReady();
    // Frozen Stage 12 source compatibility only; unreachable by design.
    // The deterministic demo never sends speech to the Napster faces.
    if (false) {
      const danaReply = DANA_DEMO_REPLIES[0];
      postToAvatarFrame("dana-avatar-frame", { type: "speak", text: danaReply });
    }
  } catch (e) { setStatus("Error: " + e.message); demoRunning = false; }
});

$("skip-demo") && $("skip-demo").addEventListener("click", () => {
  stopDemoFlow();
  hideNarrationFallback();
  setStatus("Demo skipped. Take your seat to practise.");
});

$("save-evidence-snap") && $("save-evidence-snap").addEventListener("click", () => {
  try {
    const ts = Date.now();
    const html = document.documentElement.outerHTML;
    const blob = new Blob([html], { type: "text/html" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "sahai-stage-8-evidence-" + ts + ".html";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 1000);
  } catch (e) {
    const btn = $("save-evidence-snap");
    if (btn) btn.hidden = true;
  }
});

$("back-to-lobby").addEventListener("click", () => { stopDemoFlow(); show("landing"); });

// ---- Move napster-avatar into dana column when entering practice ----
function attachAvatarToDanaColumn() {
  const wrapper = $("napster-avatar-wrapper");
  const danaCol = $("dana-col");
  const avatarEl = $("napster-avatar");
  if (avatarEl && danaCol && wrapper) {
    // Hide placeholder frame, insert SDK mount inside the avatar slot
    const practiceAvatar = danaCol.querySelector(".practice-avatar");
    const placeholder = practiceAvatar && practiceAvatar.querySelector(".avatar-frame");
    if (placeholder) placeholder.style.display = "none";
    if (practiceAvatar) practiceAvatar.appendChild(avatarEl);
    else danaCol.appendChild(avatarEl);
    wrapper.style.display = "none";
  }
}

function detachAvatarFromDanaColumn() {
  const wrapper = $("napster-avatar-wrapper");
  const danaCol = $("dana-col");
  const avatarEl = $("napster-avatar");
  if (avatarEl && wrapper) {
    // Restore placeholder frame
    const placeholder = danaCol && danaCol.querySelector(".practice-avatar .avatar-frame");
    if (placeholder) placeholder.style.display = "";
    wrapper.appendChild(avatarEl);
    wrapper.style.display = "";
  }
}

// ---- Microphone check ----
async function checkMicrophone() {
  const notice = $("mic-denied-fallback");
  notice.hidden = true;
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { notice.hidden = false; return; }
  try {
    const stream = await Promise.race([
      navigator.mediaDevices.getUserMedia({ audio: true }),
      new Promise((_, reject) => setTimeout(() => reject(new Error("timeout")), 3000)),
    ]);
    stream.getTracks().forEach((t) => t.stop());
    notice.hidden = true;
  } catch (e) { notice.hidden = false; }
}

// ---- Camera toggle ----
$("camera-toggle").addEventListener("click", async () => {
  const btn = $("camera-toggle");
  if (cameraOn) {
    if (cameraStream) { cameraStream.getTracks().forEach((t) => t.stop()); cameraStream = null; }
    $("webcam-video").hidden = true;
    $("camera-placeholder").hidden = false;
    $("camera-live-label").hidden = true;
    btn.textContent = "▶ Camera off";
    btn.classList.remove("camera-active");
    cameraOn = false;
    // notify backend of denial
    if (sid) api("POST", "/sessions/" + sid + "/webcam-token", { camera: "denied", microphone: "granted" }).catch(() => {});
    return;
  }
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
    const v = $("webcam-video");
    v.srcObject = cameraStream;
    v.hidden = false;
    $("camera-placeholder").hidden = true;
    $("camera-live-label").hidden = false;
    btn.textContent = "⏹ Camera on";
    btn.classList.add("camera-active");
    cameraOn = true;
    // notify backend
    if (sid) api("POST", "/sessions/" + sid + "/webcam-token", { camera: "granted", microphone: "granted" }).catch(() => {});
  } catch (e) {
    const errEl = document.createElement("div");
    errEl.className = "camera-error";
    errEl.textContent = "Camera unavailable — allow camera access to see yourself.";
    $("camera-stage").appendChild(errEl);
    // notify backend of denial
    if (sid) api("POST", "/sessions/" + sid + "/webcam-token", { camera: "denied", microphone: "denied" }).catch(() => {});
  }
});

async function finishTakeMySeatCleanup() {
  if (sid === null) throw new Error("no session");
  demoRunning = false;
  demoToken += 1;
  // Cancel the active Puppeteer talk in its owning iframe before any destroy.
  if (demoTalkActive) {
    postToAvatarFrame(demoTalkActive.agent + "-avatar-frame", { type: "cancel" });
  }
  clearTalkTimers();
  demoTalkActive = null;
  if (demoTalkResolve) {
    const resolveTalk = demoTalkResolve;
    demoTalkResolve = null;
    resolveTalk("canceled");
  }
  stopDemoFlow();
  requestDemoAvatarDisconnect();
  const confirmed = await waitForDemoDisconnects(3000);
  if (!confirmed) {
    throw new Error("avatar teardown was not confirmed by both demo frames");
  }
  // Both iframe SDKs acknowledged teardown above. Exactly one backend DELETE
  // for the demo Dana session, attested and awaited before advance.
  await api("DELETE", "/sessions/" + sid + "/napster-session", { client_destroyed: true });
  await api("POST", "/sessions/" + sid + "/advance", { to: "take_my_seat" });
  await api("POST", "/sessions/" + sid + "/advance", { to: "practice" });
  $("practice-input").value = "";
  resetLivePracticeState();
  await seedLivePracticeFromSnapshot();
  attachAvatarToDanaColumn();
  $("demo-cleanup-error").hidden = true;
  show("practice");
  setStatus("Demonstration complete. Practice is ready. Probe for what Dana needs.");
  checkMicrophone();
}

$("take-my-seat").addEventListener("click", async () => {
  try {
    await finishTakeMySeatCleanup();
  } catch (e) {
    $("demo-cleanup-error").hidden = false;
    setStatus("Cleanup failed: " + e.message + ". Retry cleanup; practice has not started.");
  }
});

$("demo-cleanup-retry") && $("demo-cleanup-retry").addEventListener("click", async () => {
  $("demo-cleanup-error").hidden = true;
  try {
    await finishTakeMySeatCleanup();
  } catch (e) {
    $("demo-cleanup-error").hidden = false;
    setStatus("Cleanup failed: " + e.message + ". Retry cleanup; practice has not started.");
  }
});

$("finish-practice").addEventListener("click", () => {
  if ($("practice-input").value.trim() === "") {
    requestFeedback();
  } else {
    $("practice-input").value = "";
    requestFeedback();
  }
});

// ---- Transcript ----
function renderTranscript(list) {
  const box = $("transcript");
  box.textContent = "";
  list.forEach((entry) => {
    const p = document.createElement("p");
    p.style.cssText = "margin:.3rem 0;padding:4px 8px;border-radius:5px;background:" + (entry.speaker === "user" ? "rgba(68,213,189,.08)" : "rgba(80,55,120,.12)");
    p.textContent = (entry.speaker === "user" ? "You: " : "Dana: ") + entry.utterance;
    box.appendChild(p);
    box.scrollTop = box.scrollHeight;
  });
}

// ---- Coach whisper ----
async function fetchWhisper(utterance) {
  if (!sid) return null;
  try {
    const data = await api("POST", "/sessions/" + sid + "/coach-whisper", {
      utterance: utterance,
      accepted: prevAccepted,
    });
    if (data && data.suggestion) return data.suggestion;
  } catch (e) {
    // 503 = not configured, 404 = unknown session — both are silent
  }
  return null;
}

function showWhisper(suggestion, originalText) {
  whisperPending = { suggestion, originalText };
  $("whisper-text").textContent = suggestion;
  $("whisper-panel").hidden = false;
  // Mirror coach suggestion into Alex reference column
  const alexCaption = $("alex-caption");
  if (alexCaption) alexCaption.textContent = "“" + suggestion + "”";
}

function hideWhisper() {
  whisperPending = null;
  $("whisper-panel").hidden = true;
}

$("whisper-dismiss").addEventListener("click", () => {
  hideWhisper();
  prevAccepted = false;
});

$("whisper-use").addEventListener("click", () => {
  if (!whisperPending) return;
  const text = whisperPending.suggestion;
  hideWhisper();
  prevAccepted = true;
  doSendUtterance(text);
});

$("whisper-send-mine").addEventListener("click", () => {
  if (!whisperPending) return;
  const text = whisperPending.originalText;
  hideWhisper();
  prevAccepted = false;
  doSendUtterance(text);
});

// ---- Live practice transcript (Stage 16n) ----
// The live SDK owns speech/typed text; the browser only normalizes final
// `message_received` completed items and records them. No raw frames are shown
// or logged, and no Conversation system injection is used.
function practiceLiveReady() {
  return !!avatarInstance && window.__napsterAvatarReady === true;
}

function cleanLivePracticeText(value) {
  if (typeof value !== "string") return "";
  let kept = "";
  for (let i = 0; i < value.length; i++) {
    const ch = value[i];
    const code = ch.charCodeAt(0);
    if (code < 32 && code !== 10 && code !== 9) continue;
    kept += ch;
  }
  return kept.trim().slice(0, 2000).trim();
}

function normalizeLivePracticeText(value) {
  const cleaned = cleanLivePracticeText(value);
  let out = "";
  let space = false;
  for (let i = 0; i < cleaned.length; i++) {
    const ch = cleaned[i];
    const code = ch.charCodeAt(0);
    if (code === 32 || code === 10 || code === 9) {
      if (!space) out += " ";
      space = true;
    } else {
      out += ch;
      space = false;
    }
  }
  return out.trim();
}

function addLivePracticeRow(speaker, text) {
  livePracticeRows.push({ speaker: speaker, utterance: text });
  renderTranscript(livePracticeRows);
  setTurnCount(livePracticeRows.filter((row) => row.speaker === "user").length);
  if (speaker !== "user") $("dana-caption").textContent = text;
}

async function recordLiveItemOnce(speaker, text, itemId) {
  try {
    await api("POST", "/sessions/" + sid + "/transcript-record", {
      speaker: speaker,
      text: text,
      item_id: itemId,
    });
    return true;
  } catch (e) {
    return false;
  }
}

async function liveWhisperOnce(text) {
  const suggestion = await fetchWhisper(text);
  if (suggestion && suggestion !== text) showWhisper(suggestion, text);
}

function sendPracticeUserCommand(text) {
  if (!practiceLiveReady() || !avatarInstance ||
      typeof avatarInstance.sendCommand !== "function") {
    return false;
  }
  const normalized = normalizeLivePracticeText(text);
  const trigger = !!(livePracticePending &&
    livePracticePending.text === normalized &&
    !livePracticePending.reconciled);
  try {
    avatarInstance.sendCommand({
      type: "send_message",
      data: {
        role: "user",
        text: text,
        trigger_response: trigger,
        delay: false,
      },
    });
    return true;
  } catch (e) {
    return false;
  }
}

function closeLiveTurn() {
  liveTurnUserFinal = false;
  liveTurnUserPersisted = false;
  liveTurnUserPromise = null;
}

function resetLivePracticeState() {
  if (liveSpeechTimer !== null) {
    clearTimeout(liveSpeechTimer);
    liveSpeechTimer = null;
  }
  livePracticeRows = [];
  livePracticeUserItems = new Set();
  livePracticeAssistantItems = new Set();
  livePracticeUserProcessing = new Set();
  livePracticeAssistantProcessing = new Set();
  livePracticePending = null;
  livePracticeBusy = false;
  livePracticeLocalSeq = 0;
  livePracticeBufferedAssistant = null;
  closeLiveTurn();
  hideTypedPracticeFallback();
  hideWhisper();
  prevAccepted = false;
  renderTranscript([]);
  setTurnCount(0);
}

async function seedLivePracticeFromSnapshot() {
  if (!sid) return;
  try {
    const snap = await api("GET", "/sessions/" + sid);
    livePracticeRows = (snap.transcript || []).map((entry) => ({
      speaker: entry.speaker,
      utterance: entry.utterance,
    }));
    renderTranscript(livePracticeRows);
    setTurnCount(livePracticeRows.filter((row) => row.speaker === "user").length);
    const danaLines = livePracticeRows.filter((row) => row.speaker !== "user");
    if (danaLines.length) {
      $("dana-caption").textContent = danaLines[danaLines.length - 1].utterance;
    }
  } catch (e) {
    // A snapshot is a convenience seed; an unavailable one never blocks typing.
  }
}

function showTypedPracticeFallback() {
  const el = $("live-typed-fallback");
  if (el) el.hidden = false;
  setStatus("Live transcript unavailable — type instead.");
}

function hideTypedPracticeFallback() {
  const el = $("live-typed-fallback");
  if (el) el.hidden = true;
}

async function persistPendingTyped(pending) {
  if (pending.recorded) return true;
  const ok = await recordLiveItemOnce("user", pending.text, pending.itemId);
  if (ok) pending.recorded = true;
  return ok;
}

async function sendPendingTyped(pending) {
  if (pending.sent) return true;
  const ok = sendPracticeUserCommand(pending.text);
  if (ok) pending.sent = true;
  return ok;
}

function unlockTypedAfterEcho(itemId) {
  const pendingId = itemId;
  setTimeout(() => {
    if (livePracticePending && livePracticePending.itemId === pendingId) {
      livePracticePending = null;
      livePracticeBusy = false;
    }
  }, 8000);
}

async function beginLiveTypedTurn(text) {
  if (livePracticeBusy) return false;
  livePracticeBusy = true;
  hideTypedPracticeFallback();
  const itemId = "local-user-" + (++livePracticeLocalSeq);
  const pending = {
    text: normalizeLivePracticeText(text),
    itemId: itemId,
    recorded: false,
    sent: false,
    reconciled: false,
  };
  livePracticePending = pending;
  liveTurnUserFinal = false;
  liveTurnUserPersisted = false;
  liveTurnUserPromise = null;
  addLivePracticeRow("user", text);
  if (!(await persistPendingTyped(pending))) {
    livePracticeBusy = false;
    showTypedPracticeFallback();
    return false;
  }
  liveTurnUserPersisted = true;
  if (!(await sendPendingTyped(pending))) {
    livePracticeBusy = false;
    showTypedPracticeFallback();
    return false;
  }
  liveTurnUserFinal = true;
  liveTurnUserPromise = Promise.resolve(true);
  unlockTypedAfterEcho(itemId);
  await liveWhisperOnce(text);
  await flushLiveBufferedAssistant();
  return true;
}

async function retryPendingTypedTurn() {
  const pending = livePracticePending;
  if (!pending || pending.reconciled || livePracticeBusy) return;
  livePracticeBusy = true;
  hideTypedPracticeFallback();
  if (!(await persistPendingTyped(pending))) {
    livePracticeBusy = false;
    showTypedPracticeFallback();
    return;
  }
  liveTurnUserPersisted = true;
  if (!(await sendPendingTyped(pending))) {
    livePracticeBusy = false;
    showTypedPracticeFallback();
    return;
  }
  liveTurnUserFinal = true;
  liveTurnUserPromise = Promise.resolve(true);
  unlockTypedAfterEcho(pending.itemId);
  await liveWhisperOnce(pending.text);
  await flushLiveBufferedAssistant();
}

async function handleLiveUserFinal(text, itemId) {
  if (livePracticeUserItems.has(itemId) ||
      livePracticeUserProcessing.has(itemId)) return;
  livePracticeUserProcessing.add(itemId);
  const normalized = normalizeLivePracticeText(text);
  const pending = livePracticePending;
  if (pending && !pending.reconciled &&
      (pending.itemId === itemId || pending.text === normalized)) {
    if (!(await persistPendingTyped(pending))) {
      livePracticeUserProcessing.delete(itemId);
      livePracticeBusy = false;
      showTypedPracticeFallback();
      return;
    }
    pending.reconciled = true;
    livePracticePending = null;
    livePracticeBusy = false;
    livePracticeUserItems.add(itemId);
    livePracticeUserProcessing.delete(itemId);
    liveTurnUserPersisted = true;
    liveTurnUserFinal = true;
    liveTurnUserPromise = Promise.resolve(true);
    return;
  }
  livePracticePending = null;
  livePracticeBusy = false;
  liveTurnUserFinal = true;
  liveTurnUserPersisted = false;
  const userTurn = (async () => {
    const recorded = await recordLiveItemOnce("user", text, itemId);
    if (!recorded) {
      livePracticeUserProcessing.delete(itemId);
      liveTurnUserFinal = false;
      liveTurnUserPersisted = false;
      showLiveTranscriptUnavailable();
      return false;
    }
    livePracticeUserItems.add(itemId);
    livePracticeUserProcessing.delete(itemId);
    liveTurnUserPersisted = true;
    addLivePracticeRow("user", text);
    await liveWhisperOnce(text);
    return true;
  })();
  liveTurnUserPromise = userTurn;
  const persisted = await userTurn;
  if (persisted) {
    await flushLiveBufferedAssistant();
  }
}

async function handleLiveAssistantFinal(text, itemId) {
  if (livePracticeAssistantItems.has(itemId) ||
      livePracticeAssistantProcessing.has(itemId)) return;
  livePracticeAssistantProcessing.add(itemId);
  if (!liveTurnUserFinal) {
    livePracticeBufferedAssistant = { text: text, itemId: itemId };
    livePracticeAssistantProcessing.delete(itemId);
    return;
  }
  if (liveTurnUserPromise) {
    const persisted = await liveTurnUserPromise;
    if (!persisted) {
      livePracticeAssistantProcessing.delete(itemId);
      return;
    }
  }
  if (!liveTurnUserPersisted) {
    livePracticeAssistantProcessing.delete(itemId);
    showLiveTranscriptUnavailable();
    return;
  }
  const recorded = await recordLiveItemOnce("assistant", text, itemId);
  if (!recorded) {
    livePracticeAssistantProcessing.delete(itemId);
    showLiveTranscriptUnavailable();
    return;
  }
  livePracticeAssistantItems.add(itemId);
  livePracticeAssistantProcessing.delete(itemId);
  if (livePracticeBufferedAssistant &&
      livePracticeBufferedAssistant.itemId === itemId) {
    livePracticeBufferedAssistant = null;
  }
  addLivePracticeRow("assistant", text);
  await fetchCoachHint(
    livePracticeRows.filter((row) => row.speaker === "user").length || 1
  );
  closeLiveTurn();
}

async function flushLiveBufferedAssistant() {
  const buffered = livePracticeBufferedAssistant;
  if (!buffered) return;
  const itemId = buffered.itemId;
  if (livePracticeAssistantItems.has(itemId) ||
      livePracticeAssistantProcessing.has(itemId)) return;
  livePracticeAssistantProcessing.add(itemId);
  if (liveTurnUserPromise) {
    const persisted = await liveTurnUserPromise;
    if (!persisted) {
      livePracticeAssistantProcessing.delete(itemId);
      return;
    }
  }
  if (!liveTurnUserPersisted) {
    livePracticeAssistantProcessing.delete(itemId);
    return;
  }
  livePracticeBufferedAssistant = null;
  const recorded = await recordLiveItemOnce(
    "assistant", buffered.text, itemId
  );
  if (!recorded) {
    livePracticeAssistantProcessing.delete(itemId);
    livePracticeBufferedAssistant = buffered;
    showLiveTranscriptUnavailable();
    return;
  }
  livePracticeAssistantItems.add(itemId);
  livePracticeAssistantProcessing.delete(itemId);
  addLivePracticeRow("assistant", buffered.text);
  await fetchCoachHint(
    livePracticeRows.filter((row) => row.speaker === "user").length || 1
  );
  closeLiveTurn();
}

function showLiveTranscriptUnavailable() {
  setStatus("Live transcript unavailable — type instead.");
  $("practice-input").disabled = false;
  $("send-utterance").disabled = false;
}

function handlePracticeData(evt) {
  if (!evt || typeof evt !== "object") return;
  if (evt.event === "speech_started") {
    if (liveSpeechTimer !== null) {
      clearTimeout(liveSpeechTimer);
      liveSpeechTimer = null;
    }
    closeLiveTurn();
    hideTypedPracticeFallback();
    return;
  }
  if (evt.event === "speech_stopped") {
    if (liveSpeechTimer !== null) clearTimeout(liveSpeechTimer);
    liveSpeechTimer = setTimeout(() => {
      liveSpeechTimer = null;
      if (!liveTurnUserFinal) showLiveTranscriptUnavailable();
    }, 5000);
    return;
  }
  if (evt.event !== "message_received") return;
  const message = evt.data && evt.data.message;
  if (!message || typeof message !== "object") return;
  const role = message.role;
  const action = message.action;
  const itemId = message.item_id;
  if (role !== "user" && role !== "assistant") return;
  if (action !== "completed") return;
  if (typeof itemId !== "string" || !itemId) return;
  const text = cleanLivePracticeText(message.content);
  if (!text) return;
  if (role === "user") {
    if (liveSpeechTimer !== null) {
      clearTimeout(liveSpeechTimer);
      liveSpeechTimer = null;
    }
    hideTypedPracticeFallback();
    handleLiveUserFinal(text, itemId).catch(() => {});
  } else {
    handleLiveAssistantFinal(text, itemId).catch(() => {});
  }
}

$("live-typed-retry") && $("live-typed-retry").addEventListener("click", () => {
  retryPendingTypedTurn();
});

// ---- Send utterance ----
// Enter submits the message; Shift/Ctrl/Cmd+Enter keep the browser default
// (multi-line or platform behaviour) and do not send.
$("practice-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    $("send-utterance").click();
  }
});

$("send-utterance").addEventListener("click", async () => {
  const text = $("practice-input").value.trim();
  if (text === "") { await requestFeedback(); return; }
  if (practiceLiveReady()) {
    if (livePracticeBusy) return;
    $("practice-input").value = "";
    beginLiveTypedTurn(text);
    return;
  }

  // Show whisper if coach is available, then let the user decide
  $("send-utterance").disabled = true;
  setThinking(true);
  const suggestion = await fetchWhisper(text);
  setThinking(false);
  $("send-utterance").disabled = false;

  if (suggestion && suggestion !== text) {
    // Let user decide: use suggestion or send their own
    $("practice-input").value = "";
    showWhisper(suggestion, text);
    return;
  }
  // No whisper (not configured or same text) — send directly
  await doSendUtterance(text);
});

// ---- Coach Alex hints + auto-debrief (Stage 15) ----
function coachHintsBox() { return $("coach-hints"); }

function showCoachThinking(text) {
  const box = coachHintsBox();
  if (!box) return;
  box.innerHTML = "";
  const p = document.createElement("p");
  p.className = "coach-placeholder";
  p.id = "coach-placeholder";
  p.textContent = text;
  box.appendChild(p);
}

function clearCoachHints() { showCoachThinking("Alex is watching…"); }

function renderCoachHint(turn, hint) {
  const box = coachHintsBox();
  if (!box) return;
  const placeholder = $("coach-placeholder");
  if (placeholder) placeholder.remove();
  const row = document.createElement("p");
  row.className = "coach-hint";
  const label = document.createElement("b");
  label.textContent = "Turn " + turn + ": ";
  row.appendChild(label);
  row.appendChild(document.createTextNode(hint));
  box.insertBefore(row, box.firstChild);
}

async function fetchCoachHint(turn) {
  try {
    const data = await api("GET", "/sessions/" + sid + "/coach-hint");
    renderCoachHint(turn, (data && data.hint) ? data.hint : "(Coach unavailable)");
  } catch (e) {
    renderCoachHint(turn, "(Coach unavailable)");
  }
}

function renderDebrief(data) {
  $("debrief-summary").textContent = data.summary || "";
  const strengths = $("debrief-strengths");
  strengths.innerHTML = "";
  (data.strengths || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    strengths.appendChild(li);
  });
  const improvements = $("debrief-improvements");
  improvements.innerHTML = "";
  (data.improvements || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    improvements.appendChild(li);
  });
  const scripts = $("debrief-scripts");
  scripts.innerHTML = "";
  (data.scripts || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item;
    scripts.appendChild(li);
  });
}

async function showAutoDebrief() {
  $("practice-input").disabled = true;
  $("send-utterance").disabled = true;
  showCoachThinking("Getting Alex's feedback…");
  try {
    const data = await api("GET", "/sessions/" + sid + "/debrief");
    renderDebrief(data || {});
    show("debrief");
  } catch (e) {
    $("practice-input").disabled = false;
    $("send-utterance").disabled = false;
    setStatus("Debrief unavailable: " + e.message);
  }
}

$("practice-again").addEventListener("click", async () => {
  try {
    await api("POST", "/sessions/" + sid + "/advance", { action: "practice" });
    $("practice-input").value = "";
    $("practice-input").disabled = false;
    $("send-utterance").disabled = false;
    resetLivePracticeState();
    await seedLivePracticeFromSnapshot();
    clearCoachHints();
    prevAccepted = false;
    hideWhisper();
    show("practice");
    setStatus("New attempt. Discovery starts again.");
  } catch (e) { setStatus("Error: " + e.message); }
});

async function doSendUtterance(text) {
  if (practiceLiveReady()) {
    beginLiveTypedTurn(text);
    return;
  }
  $("send-utterance").disabled = true;
  $("practice-input").value = "";
  setThinking(true);
  try {
    const reply = await api("POST", "/sessions/" + sid + "/practice", { utterance: text });
    const snap = await api("GET", "/sessions/" + sid);
    renderTranscript(snap.transcript);
    const userTurnCount = snap.transcript.filter((t) => t.speaker === "user").length;
    setTurnCount(userTurnCount);
    // Update Dana caption with her latest line
    const danaLines = snap.transcript.filter((t) => t.speaker !== "user");
    if (danaLines.length > 0) {
      $("dana-caption").textContent = danaLines[danaLines.length - 1].utterance;
    }
    setStatus(reply.hidden_need_revealed ? "Dana has revealed a constraint." : "Keep probing.");
    // Stage 15: coaching tip after the exchange, then auto-debrief at six turns.
    await fetchCoachHint(userTurnCount);
    if (userTurnCount >= 6) {
      await showAutoDebrief();
      return;
    }
  } catch (e) { setStatus("Error: " + e.message); }
  finally { setThinking(false); $("send-utterance").disabled = false; }
}

// ---- Feedback ----
async function requestFeedback() {
  $("send-utterance").disabled = true;
  setThinking(true);
  try {
    const fb = await api("POST", "/sessions/" + sid + "/feedback", {});
    const score = fb.evidence_score;
    $("feedback-score").textContent = "Evidence score: " + score + "/100";
    $("score-num").textContent = score;
    const ul = $("evidence");
    ul.innerHTML = "";
    fb.evidence.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = "“" + item.utterance + "”: " + item.note;
      ul.appendChild(li);
    });
    detachAvatarFromDanaColumn();
    show("feedback");
    setStatus("Feedback shown. Retry to practice again from the same starting point.");
  } catch (e) { setStatus("Error: " + e.message); }
  finally { setThinking(false); $("send-utterance").disabled = false; }
}

// ---- Coach summary ----
async function loadCoachSummary() {
  if (!sid) return;
  try {
    const data = await api("GET", "/sessions/" + sid + "/coach-summary");
    $("stat-shown").textContent = data.turns_shown;
    $("stat-accepted").textContent = data.turns_accepted;
    const rate = data.turns_shown > 0 ? Math.round((data.turns_accepted / data.turns_shown) * 100) : 0;
    $("stat-rate").innerHTML = rate + "<i>%</i>";
    const list = $("corrections-list");
    list.innerHTML = '<div class="section-label">KEY CORRECTIONS <span>' + (data.corrections || []).length + ' NOTES</span></div>';
    (data.corrections || []).forEach((c) => {
      const row = document.createElement("div");
      row.className = "correction-row";
      row.innerHTML = '<h3>Turn ' + c.turn + '</h3><p>' + (c.note || "") + '</p>';
      list.appendChild(row);
    });
  } catch (e) {
    // Summary endpoint not yet implemented — show placeholder
    $("stat-shown").textContent = "—";
    $("stat-accepted").textContent = "—";
    $("stat-rate").innerHTML = "—<i>%</i>";
  }
}

$("go-summary").addEventListener("click", async () => {
  await loadCoachSummary();
  show("summary");
});

$("retry-button").addEventListener("click", async () => {
  try {
    await api("POST", "/sessions/" + sid + "/retry", {});
    $("practice-input").value = "";
    renderTranscript([]);
    setTurnCount(0);
    prevAccepted = false;
    hideWhisper();
    attachAvatarToDanaColumn();
    show("practice");
    setStatus("New attempt from the pivot. Discovery starts again.");
  } catch (e) { setStatus("Error: " + e.message); }
});

$("retry-button-summary") && $("retry-button-summary").addEventListener("click", async () => {
  try {
    await api("POST", "/sessions/" + sid + "/retry", {});
    $("practice-input").value = "";
    renderTranscript([]);
    setTurnCount(0);
    prevAccepted = false;
    hideWhisper();
    attachAvatarToDanaColumn();
    show("practice");
    setStatus("New attempt from the pivot.");
  } catch (e) { setStatus("Error: " + e.message); }
});

$("start-over").addEventListener("click", () => { show("landing"); });

// ---- End and delete ----
$("end-and-delete").addEventListener("click", async () => {
  const btn = $("end-and-delete");
  const cleanup = $("cleanup-status");
  btn.disabled = true;
  setThinking(true);
  try {
    if (sid === null) throw new Error("no session to delete");
    const receipt = await api("DELETE", "/sessions/" + sid);
    cleanup.textContent = "Session deleted. Vendor: " +
      (receipt.vendor_session_destroyed ? "none left live" : "retained for retry") +
      ". Attempts: " + (receipt.attempts || 1) + ".";
    cleanup.hidden = false;
    // Stop camera if on
    if (cameraStream) { cameraStream.getTracks().forEach((t) => t.stop()); cameraStream = null; cameraOn = false; }
    detachAvatarFromDanaColumn();
    setStatus("Session deleted. This rehearsal’s local data is gone.");
  } catch (e) { setStatus("Cleanup error: " + e.message); }
  finally { setThinking(false); btn.disabled = false; }
});

window.addEventListener("beforeunload", function () {
  if (avatarInstance && typeof avatarInstance.disconnect === "function") {
    try {
      console.log("[Napster] disconnecting practice avatar on unload");
      avatarInstance.disconnect();
    } catch (e) {}
  }
});
</script>

<!-- Hidden actions bar (kept for test compat — always in DOM, hidden by default) -->
<div id="actions-bar" hidden></div>

</body>
</html>
"""


AVATAR_FRAME_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Saha AI — live avatar</title>
<style>
html,body{margin:0;height:100%;background:transparent;overflow:hidden}
body{font-family:Arial,Helvetica,sans-serif;color:#d2dadf}
#avatar-stage{position:relative;width:100%;height:100%;min-height:120px;display:grid;place-items:center;border-radius:10px;overflow:hidden;background:linear-gradient(145deg,rgba(45,80,100,.4),rgba(20,35,55,.8))}
#avatar-stage video{width:100%;height:100%;object-fit:cover;display:block}
.persona-portrait{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:inherit}#avatar-stage video{position:relative;z-index:1}#avatar-fallback{position:absolute;inset:0;display:grid;place-items:center;padding:14px;margin:0;text-align:center;font-size:11px;line-height:1.6;color:#9baab8;background:rgba(8,16,27,.45)}
</style>
</head>
<body data-agent="__AGENT__" data-agent-id="__AGENT_ID__">
<div id="avatar-stage"><img class="persona-portrait" data-persona="alex" data-testid="alex-persona" src="data:image/png;base64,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" alt="Alex — Candidate" style="width:100%;height:100%;object-fit:cover;border-radius:inherit"><img class="persona-portrait" data-persona="dana" data-testid="dana-persona" src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAKwAAAC7CAYAAAD44nX7AAAAAXNSR0IArs4c6QAAAARnQU1BAACxjwv8YQUAAAAJcEhZcwAADsMAAA7DAcdvqGQAAPtKSURBVHhe3P3pj21plt6H/d5pD2eM4cYdc7g5Z1dVd1exupvNbopdLDZHSQBpWjQJUrBhCLAM0LIlU4ANS/CFDVgG/Nlf/RcY9kdDEAFJpCSqOXQXa8isyqzMm5l3jrgxnWFP7+QPa5+4t7Kyu0ttQwC1C7si7skTcXbsvd71rvWsZz1L/Y3/5P+Vp5MJk9mEaVlzsNynso7oM5nEaXPKtt2yaTa0XUMIEasKUlAQLaWtKZzD1Ir5rGZWl1ROMSkd+/MpWkWMMVhnsVZjiDgUThusMhilGYaBrBXZarCGrDIqJRTA+P95PEHL9wpUzrird8j/yyHvfPk1qxRkeeXn/+v4+xVE/dKLf9iRQY9f/6hDAeqPec/VYfTPXhCQUvrZF/6Q177qUCGRUaQsl5myIsaE0YakIIbEkBK9tqScSSmiSRgURkNOgRg8wzAwhESwUzIKQ8JpjVMapeSmpQwxZmKKxOxJKZOSQRuHNg6jM4XNGB2JocGHSBMrNm3LanXJetsQYiQnTc4OoysKN6coFFqtcc6glSH4gHnvt//1e0YnrM4oIs4YtDaEEPF+oBsG+mFg6Hui95BAoSCAyZpCOwrrKApL4TSFUVSlZVKVaJXJebzBSqEU5Dwam1KorMjIHVUaMAo0aK0wSsl7rk794tQKrTRaKbSS61GKl87dz7z0mly1fPb4ULN6cSrEwrLY9R99yGWOFvnHnLsvLxvjl/47CtAvv0GOnH/+Sr7qtS8fKsv/KRTk9OI6tCYrRcwZnyI+RsL4DJRS4liMQRu5z6BIKZOVIeida8hwdTflPmelUdoACm0yWWlyNoAm5SwPHVBklIpyDaokxEgIA5DQCrRSkBI5JqxWGAOZQRYGyIL71p/9K/ecDlgVcEahVCaR6Yeepm3xMdEPnqHrIAYMYFLCRPFatS0oC0cxAWcV1miKwlJXpVzs1fMQo+uBlDU5a9T4tyil0RqUVqgrY5UV/LLRyh8lxqKU+Fo93rQ/7syjgWR5DmKY+oXBXv23X+B42db+uGP3u9NLn5vGz939990C/vLxVcb5Va/93DEu0qu/U0FWCowl5MyQIiEEYkrEnCBntAJjLMZa5GFYkjIkZcjGkIBMIuVEIpPEbslaYbQWh6NAG1kYCkXOiZwSKQUgk3WSv1NbuqDxg8eHnhQHrIo4kwCPyj3ORKyV61PagFKEmNC355qjMjJTHRPTQ9gSQ4exClMU9AGGIZB8gJgoMpRArRNTC7MCZiVUOlCahNGJFAP9MOB9wPtI8JEwBAYf6AN0MTPETB8TIcofsTNIo/LoifOXziTeYjxVDBI2qPwLnKOhjN4zvfT97tz9G2RBfNX538VQd8cf9bm7f6f/rr/0Fzm0IutMNkrCLaNIKpNIxOiJslViVMIw3lfxtcRsSEqTtQVTyFedySoRAZ8iXQx0MTDEQEiRRAAdQCWMyTgH1oBWEXIkxkgIGZ8VIVtSyBBlN7AmYc0A4RKXL6nMCpefo+MpRkcwozNTCvUP/5vfz9P5lGAMP334hOPVwDaWDKqkHTTrTU+zWRGaFY5ApTOVyuSUcMYxm8woqoJgI9V0irYlSUv8YrRBo3E6UxmDKQypmqCVolRQKSg0TKsSrTPKyInS9AGQdTo+gYzKEtcqstxgrbGu+Aoz+pIXymrc+r708pd+Uo2G+XNvHA/Fi3jiF/J0X1oIf9ihAKt+3r3v4lWl1NXn/WIxbAaDeLisRu+oCCkzDJEheFJKKIysf0Api7YOZQxZaVJWpJyJMRGiJ9Dhg8f7TEiZnOTZFMZQWYNToFUiqYBBQVSkACHI75AFoMFolHGEAfquZegvCOESk1vqUlE5KKxGpUg7KB6vLNrN0Lpg8Ap1dnGWfRjQdc3J1vOPf/8nPFkleqY0QXO5bmjXF6TtirnN6GHD1Cn2ZhNu37rFdDpl27VcDA1JGZSr6bMjYbHGYbWh0IragLEGXTtSCjgUE2uorKWwmqouSSqRiVjn6JKFDHq83bL9SxigcgQkqYjKSXwMY5z84uG+fMRxbx7fiVISE+lx5UqolXHafPlHiSFgjJH3AXm3lY7GtPuq9VcY3Zdf+EMO8xUhQQgBrTVaa1JKxBjRWv/MzsNL1/DiyGQiRiuSVpJwpcwQwmhAkZiS3M04/qzW405nUMbJDpASMUHKnpBatt3AetszJCUOCSitociRSWFwNmNdJA6B5BM6KUmWsiErR4/CK41SlhwNYWgJ/pLt6jHLqeLb33yXW0f77M8mbNdnPD6+4A8+vuDR8QZlapSdodaXj7IPHjuds/EF/9nv/ZDPTz0tC5rouNhc0K3OUNtLpqpnr8i8erjPt7/5Nd56+w20MYSceXB2yocf3+fZeUtyM4ZoZdUqRaWgNJrSRLIZmE1q9qYzKmsxGWKMKK0xpSNbhY+JpEtAoYlAxpApjSJFT44BRSIrzYAhZTHSndH8/ANkTP8l3mKMGbU28uBTIuVMThlrft5g5eHF0UAkzraFI+dMSunKeL7KYH9hlOBLSdfub4lRPvflRfjHGawik9MgV64UGfGY3gd8TJLs5ATZkDDEEEgxorVCK0UInqoqsVrTdS1t15GdphsSmz6xHSI+ZgrrmDpLbTJTm5lODLOlYW8+Y1bUdJuOzeWWzsOqi/TKkYuaIYLTNUO3odkcgz/nvTev82u/+g6ljpQ6kYYOnxSfn8E//r0fcLryuNl1zH/4D/7dewnxIAnLZw9PudxAYIrH0gxrwrDFpR4XGt577Sa/+6/9Or/8/l1mNUS/YTpzLJYLfEw8e35O57OEBlmTI+icKbSiNJnDaeLOtQWvXT/k2nLOvC4pnKPtW4YYUM6CtiPAIocGVIoMXUOOAUNGEDBNtmI4MYaX/JnEvLuTBIUSjyAYTIKYUCmTQoSU0CisFsjsy0fOI5IxGrwxhhDDz2zZX+XZVQaTQf8hpxrP3Yfufnr3dxtjrjwr8JULgq8wWHKGoUOljMqQYoIY5W/PkoWrMWuKiCGHMGA1FCZTqMiydixKhU0dqRcoygdPTpqYNd4niBmTIwUJlzzX96e88cYRrx0dcGc5YX8xY1FXGKDve7I2uKIio7G2QCXP0K6pi8R7b9zhzsEeLg3oMGCCp9CG2XzJ0PdcrjagS8z/7v/w9+85C0pbTi+3fPr5CZvBEfWCgGXTn0HoqJWniA2/+cvv8M2vvYmiYegu0brHWU3nE0NIfPHoGa1XKFeTsCgUhdFMy4Ll1PG115fcPpxzbblgXjjqwjGZVYSsaPuBkDPKFhIEKNAqj7FlxFnNcj7jYH/BcjGjnk4xVQ1aX8FnWqmrbX53aqVQQaETaBRGaawyAqPEjErglMZqQ8zp5402g9Zm3JozIcSrRGlnpF82VnkRzJhYqPTi3BnrznABkuBzL340Z7bbBu89MUZSSqSUMEbgo5cj4y8brAYmTrOYzphNp5S2kJ8YDVhnMMh27ZUjxIBWivm04tpizuu3r3HrYMbRcsLBtGRvVtP6zLYZ6IZIyhaUxaIxMVDmwMwo3nztJrdvzbDKY3KiVFEckjH0Q6QdIklblHFoZcjRY1SPxbM3ddw52sepSIHCpkQaPDHL33/y/AKvCrQtZ5hijsfx9PiCTTOQx+3IKAnclcpY53Cu4Nr1I/Fsw8CkKpjXFXFosEbT9R0hJoqyIKWMRmO0oTCWsihYTipeubZkv7bY2EPqUUSmNdw4XLK3WJBixrcDKid0zqicUTmgyewvptw42uP2tSlHywnLScHhvGRvOqGuCpw1GCcxn9YarTRGGazS1Nowr0uO9ue8cnOf127vcbiYMJ+UOKshQ4ryeTpldEqCQsRA6BtqC9f2Zty+vuTW0ZLltKAuLUZDiJHee2IWSFA8e0TlgE0elzwuB4occAR0CqgYyCntknPxfC+dSmUWswmH+0tuHO1z42ifg/0FWkUUQTDNK5sd42gJXjA6c3R4wCu3lty9PeWVmwuO9pc4DUbLs9XGyKlk1ygLy3xSc+1gzp3rEw6XFcuJ5WhZ8vrNfd6/e4frezMqo6icYVKVuLIgJ0g5o41hPp9TKo1OgexbVOxxBPbnNQeLGqcSyffynKylKAtm8wXWOC4vN2QUOYtTIGuMsaBg8D0xRawxmP/VP/g/33t0mvngswv+4CdPCHYBxYQQPUNo6UJP3/WkGKmrinffeZeD5R6FclivyK3H6ZKtnvLJk1POLgf6XIAqISkmxjEzmoVzvHnrGjcWCasCRluUMjAWA7o+0217Uhdku9KJQidsGrB5YGoy1xYle7Wl1hkTGkzscVExKxwxDGy6DT5HEmC1xUZNGQxTHIup4ca1Kdf3LdM6UpeJeqJQFvqY2Aboo8KgKKxB5UgaWnTuuXEw4ea1Kdf2LMsKlnViVkIatrRdx5AVQWn6mHBOo9OAiVtmLnA0N1xbVtw4nHD9oGZvWZEJeCJdTnhjCcYQY49WiUzAqcS0NNy6tuBw6ThYWPYmhmVtqIwn9Q0qgdUlMWrIo+GpQGkCy4nhcFYyLTVOKQyZurIYrdh0PV1MRFPhs8LkQGWAocGkjldvHjAtDSYPGDrILSoFCuPw3rPZbonKEFD0IRLIuKokG8t8b8G1eYXLCp0SOiaMAuscSWmeX2wYIthiQswFCU2OiRwzXdeDUlT1BOMsgQz1hBNVcP/5luPLgW2rMO9++3fvfXT/CZ89ek4bNMmUJGWIMeKTZ9M1DEOPzpEcPIvJhNdfuUVVSGk195nWZz56vubD+484W3dkXeOTQilNXRqWdcm1vRmv315Qmh5jDaaoSBh8EshptR5YbbfEmNHGgkW8bIoUBmaTkoO9OU4rsu/JwUtVRpVEFNuuZTP0xDGAMMpSZEuFY1qWHB5UTGuB2MgDWieM0WhrSdkwRKnY6JQhR1IMGJ2Z1QVHB3vMyoJCZ0wOOCUVGWssXch0PoF2KG0orcFkT6kTi8qxP62ZVIaqtBSFwVpDWVcoYxlSZsiZnMEYUCpDDpTGMJ9WzCuH04pCgUXixbK0WFvgI/ioMaYaw5gEOVBXhuW8ZllZnJGkUq5VM5k4tKvofaL1AaUNViV0TuQYqArDjaM9JpVs1yp5IKG0oiin+AQnlxsaD8pV+BFZ0UYBiUldcbSYUlpNToJGuKIka8vT0zUPTy7wuiTrgqzcGL8HQvAMvuPi8pyYErYowRgu+8DHT064/+AZm3Ugqwrz1q/97r3LbmCICp8USRnQmpgyKWVa35OjpzSGNAyEwbNcHlKWJbY0nG08Xzy/5AefP+HzJ2f0QeEmc0matKKuLHWlqWrD3rKiLMAUJUpbglEMSbEdEmerNZu2I2uLcmasSGVyjjhnmE1qFrMpOSf8IDiisSXogtZHVl1L66NcPwqjDAZDYQsmdcneUuOMQFQp+jGDNlhr8UHRtQMxZTJB4uEYKZxmMZmyt5hQagU+oiJoZUgZbFVL5tx6jLZYYyiURudEZS3L2ZRpVeCMxhip/iilsVaTsqbtPD5IXGqswHg5JarCMqtLZnVBoTJWZWz2aDK2KFGuYLP1bJoB60pBK7KEClVZMJ9NmDs3cgIyWYExGmMU2hnWW0/bdRRFIRFFliC7sI795ZRJba9KdEYbtKswrqRPlmenG9oAtpxItSslVAqoHDE6sZjVLOYFpbMoV4K2bHv47Ok5x5cdqpyPbBItwIhKxDiIgwyBs4tLnp9f8PDpcz558IjT1Ybj4wtULiiKGebdP/c373ks2ZSyRRgreKmUmxiiJ3hP6RxKKbabhqfHp5ytOp48b/jw/gM++PQRTy5bVm0k6gJTTDBliXWK+bSkqjQpdiiT0TrjY6KNsOkimz6w7jzn6zVDAl0WAraPcRwgmbmWZAmFEA+UAmXwybJqWtZdh89IGS8rDAZSxhpLWVompUIcYyKniFICqGtt2bQDq82GlCEh71MqU1jhREwKh1VI0hYSWimi0gwBmj7QD5E8ogwGUDFQO8fefEbl5PchERoZCBF8zGzajsGPXmisbaqcMQpKA/uLCpfB5oAlopXGK0sfYLUZaIeAMlbuxS5+NRqrNZXJWC18C8gorfEB+pBYbVrabkCNKIRWgriQhajkXCn33ViUMUQsTVCcrTqOL7ZE7dBlTUxj7J3k2qIfWG9WtD6TdIFPilUbefD0gqfnDas+QzHDJyC/gNFSisQsyNKq7bjYdpw3gVU3kIAQFNrVoBzmve/+7Xsxa7lhWmOdxbniCq9s+oa+77DWorVl23Q0/cD5puHBs1O+OD7jZNOy9ZqkC6KyZG0pq5KysiyXU6ZTR1IeraFtWi43clGX25ZN2zMk2HQ9WINxBSGOUNOIieYsGXImUxQVRVmStcAr/aBYbTua3o8kDD0WARQ5ZYzSOKcoC421akw0NFobUAalpZq3bVqUNkTGpEQLL6LUmrosKCxjPKilEgesm5629cQkTCiNkgpcjBTOMZvV1JVg0bLS5PqS0sSsWLc93RAw1hGSkH4UCWLAAkf7E8nmc8Jk2REGZdj2mab1BDTKCFKttTiYlBOkRKnBOYuxu8KyXELbBdZNTzcInyBlMVZrDcEPpJDEIWSNsZaUNV2Ayzbx7HTF+abFFDVoRwxx5ApEjNHEFGnalkdPT3h6fMGz55d88fiEk/MtWw9tkEJPiAmVo7D3rJSGhOOgBA41JVEXYEvIGWsrMpa2j5iv/cW/d0+2RmHjGCtbW84Qs5TxdjhkSpmkFLqUgL1LELQTQ0XwU6UNZVkyqQtKZ7AGVJZtNsRA6CPdEGl9YkgQsqYfPYXEky/gqRTFSOV2K7TR9ENP23W07cC29VyuO4aYiVkRM8QMRlu0MmgrBj+EHnKgKAsUipgU2hpCVFyuOtZNKyEQkEYvbrSUS3NKBB/GB6hJSdH6yMZ7mj7Q+UBCHm5O445ghWTSNi1F6XCFHe+nwpaGkBSrdqDpBkLK+DSyRrKQeYyClAI5QVU6nDVCFUSz7jWbJtD0niFEfEpCbhkLJ2RFihGip/ceHyW0S8i9eX6+4WLdEjOgrTgFLc9XG0ciM3QDm7ZjtW44v9hwsWo5vmw4XUnSlJQh5czgPcZa3Lj7MiZYPibWbcu66WmGxHZIDEmTTUlCEBmjJOtXRpPJhCQEnYBmSOCTPCeVMzFCVpYQwHztL/yde1oprDUj08pRlgXGWKGBkYghEmKUmpMy46lJ2pC1IaPRSjxzWRZMpzWzaUXlLGUh26SA7BoVJcnJWJR2grdq8TyCJ4qnENc6QjWjtx98YAiRfvC0vTzwhCVmRUaB0oLvjXV5pYTelRXEFMlo2j6ybXraLnGxalg1La0PZKVQ2pCUFP8VWbzW+Lm992y7wLrrWQ8DmxBpBk8fAjFnYUNpoT4m8ZP4lOiHAVcWWGcISTP4zOW2Z90OtD4QlUVpK1gtIzaL1ECG3pPRRAwhy4M8W8tCGUKQTFprsvAJR66DhBYZ2HYd600z3rfE+brh9GLNdggkZcnGgpafe4Fba8AQQqbpPJtNz+WmYzMEhqRQ2jJ4z6ZpcM6NaI/sSChNUln+HmXH6xbjC1mTlbCulMpYs4NKHRHG/CGTknB3wWC0xmqFUg60IwHml7/7P7mn4Aobq6qKqqowRt6AVsScGEIg54y19opatqOUATjjqMuSqiqZ1xWzuqK2Fmc0xEyMGbKFaEhRvIWUBASUF56rhiyx3otDbiRaMF3MyLMcqzQxGtn+tRlhMjNGilc7G1kpfMqEpMW7d4GuD3RDZEiZgCIqJeQMCZJHtB8pbRpFnwLb0NPGQJ8TfRKvkMaYWmkJqZJW8gBQBMDHREyadohs255t17PadnRDoE+GpAuUsaiUxiKCfH5WQqfufGLTRc7WHaerjq4TY/U5CwtLG2IWRprKGjUyLvoY8RFCynRePHI3RLZ9xKOJWhb6VUVYnCygCQFQFm0KrK3QRcXGJ7lXCUKQcEJrNfINkmCnIMmf1qAcIWYGH8V7JkkodwGKMhrnHNoKkpGShBfy/GWHK7TBaYcyDmusGOyvfvdv3tMKrDU466jrmqqegNaEnEcCqhYPG+JVAgFyk1AJhaKyFXVRUBWOurTUVnA/FTMhJGJQ6Gwg5CuWIFmoKIW1I2lbyri7W5dHLyncWPFa8jxHL5qVlH9H73C1esRFgoKsxPtFLfFYSoacDTFpME7KwNqQtFQuLZKt734+aQ3OEJUiakWwgrkmxMDFUMWLp5yISsKKqA1JO6xxdINn23b0vaf3ER8TQzZEZQlKQjGbIvoqNVNkJdS+Lip81kRV4pMmxSgMLD2GMIzeHYVCo0bCr1fCitLWkhIMCbJxBDRJWQIGHyMqR3LK0nUgCNjVwkcZUlKEbBi0oR88fhjIvOAchBgIIUoChpTw1EgSSgkJ6MZ8IueAyUL5zEZLcq+NhF3BE0fKqE4JRx6RjQptLdpYqXxqtdvAEsL+GqsgIwlXoaSjwFoU4yoZty0p8ykMYLXCWjA6o2IixUjykegjyQs4TJJWirBjAcVMTMKM39XU5Xv1wmhHT5fHFo+U9OidLdiCfEWHk20lpitXMR5iACkrfIiEHK+835ASQWXxrDvkgTGrz2IMkUQ7BIac8FrRZ0WXEyFDzJlIJuZESBG/Sw6VLHRtNCFDQIEpSMYRsiJqR9bCOd1R+GRxvXzKFuqjFDSGrBmylljfSMtIypkU41gNlFP+ZEUx1uz9iBEXZYWPmZAUKItCkxKE+FL3QUzy75jwKTKkiAfCuMPGLNcVU2aI8QUtIwtzDm1QY5dCTPnKi1pnUXpc0CmMEJbHBym7xhjJMZJjIKUoT2wsy1trsFrgR2ct5ht/8W/fU9pirMMVBXVdUZUFCrkZEOm7nq7piCFCUigsKhtUsmhVYJWjLCxF4XDWYq3FOgvjFiFb9Mg8H4nAWUXhv2owzqDNGEOmLLVtPcJaI3k7JYmN8ogPpqxIaSQdjsa26yCIKUtf2Oh5jcrYFDC7QCJHUAFUBBXHMqpsRWm3VJQSz7WjJWZQWY0L1Agi8NKplJSCtZJN2eSEzgFFxIyeRxbfyBlQspSMimOFa6Q4ysbDGNFhTEbpjEKuP6skYUiW+2WUgShbrQK0ztKbFXtc8lg1UhflVqLJYhjRy31wlqT1GF5A1Em6I6yWCE4FAhGQpFa2eGmbuUp2kaQwo9FGFqFPiRQTMUdQElbGnIXuqGWxKyOGmJUiKUXIkJQiaU3S0nbjYsCSpBsmZ8zX/vzfupdHapxzjqIoKFxBTJHgvdTJ+46+H4RDmRX6RSQi2bjWOC1hhTEao7VktoIvkXN8wZwyYoBKZSGlKDXGrBIeyGNCDDyPqzhKvTqmTM672FdLaBBfcqdKvuQsC0F+99j3NTY1KnhBkxpx3qvXAUbSzUsv7Ezypf/90ccLM9593pf+4+7bK9vN49/zpfeK+Y7RvpxXf+0LuycnCcuUGn+nypgUhDh0dQFqjC3lTfJFESS4gSwxZE6yr6iXdl4Jt6RhFCXciRDCWPOXcCKP1xFTGLfun+XtDiEwBC+NiiOdU2stWDBZfucYD2cga41RCpczWoMeq3Y650hKL848uu0QAz4OBD9IdSgFqWqM5rK7gQrZil6+uJzlgoRh9IJplFIieGmLCTERoyAQXe/puo5uGAhRAu+YMz5mhhDHLD3Q9QPd4OmveJ1JepNGNtOIiF2FE/9DOHKW2Hp3/qKH+FlBLHZeW2kjhSHjsLbA2AKjxnfmBCnIGQPJD2TvUSliSBQa6sIwqxwTp7EkSJ4cPTkM5NCTQo8f+hfJlZLFnWIkjn2B7bah2WwZ2o6h7/F9TxgG4uDxXU/wXnb2K8MVjNGMZB3zjd/9H98D0EZjnaEoHMYaYvTyC4eeYSzJ5iRVnt2FSHlN6HzOGtwYEjhnKZz9iowfIiMtc/QwjBhiHmENRg8ZScSUCTGPhpkkDABSetG+AdLjsUMspDqmXnjY0ZtcQWV/7KG//MJ/T8fPf27+imsWb/ezR0ov+uKUkhxAQhy5wUm9CJ12TySPnlYreaYKrsIihdwv8dwg2INAV2aML40CRZKcR6uxEilxtWZsME3iwMLg6buevhuNdBggyw5rtGS7MQQpROSMymPVUGusQip21pJHFp70U40t2eIRAzG+ONN4kncedhfkv1jD2kj8oscPMuP3L59KjYY2biMh7fA3gV+8j3jvxXsmCHnsQ4qZIUHEEJO81odE7wMp7jy5FBn+h3T87K4l5y96XO1/6sWeKIUVaSTMWWIKZ4xoRGiD0bLtG2XE4GIihXhViGAMM+rSsZhOmE9qFtOK2aRmPqmZTkqcFUe162JQWTxsipHgA0M/0Hc9m/WG7WZLs9nSbBvaphXvOn5eHsMNiW+5wrjNN/7C37wXRoxVa+lNjzHivbRYxGEgeI8Pwt8kZ3JMYoBaYY2hLAuK0mGtpSwLqrIQT7tDFrKw5lNMeMbA3YfR673wGDmLq7TO4XMSnDUhGGpI+JhAmRHikGpcDl5W6lihG6Hcf+U8rNzaP944v/ye3fkzHhbGXceMLdJSTRInIZi48HYlKk5Iwic3TRIopcUr5/HaQPIIuS4FI1owMlikmpYFslRqLBNHcUB91+GHgb5/4WVTkn46o1/0ysUoXDszolQAxiisk78jxIT52nf/xr0QAwjGhbGGlBPe98J29730jw8DOUa5EYxEYISlXxSOqq4pyoKqKimK4ooUzZXXjsSU2faeYejxPggckrMwgkZL292PAYHAfEwSx4bE4IVkIpCPBYTPafUO0xvDjN29/1fIYAX9+JMdXzbYnQ9QSo8aAkl2sJjGVpco2HjOoMwITUkpVL4f/z0iMRLCCQyWx9J2HosjKSmGJM4keslJyJngA+12y3azoe96htFYfT+QguRKRmucsWilBZKTD5DkMsnOqcxVJknwEfPe7/wb97wfRKpGK4zRpBQZvCRcvuvo245h6OViYiJnyQK12glnFFQTMdiyKIX5QyaGSAwe7we89wxD4HKzpetG1CFKwmStxRgjqznKzQ1ZsL7BB0nKeo/3XqpLkobK52fpDhWD1f/KxrD/fzVYGIsq4hV9CPggOYEY7YvE12fFEGEIWZxCzOP3cvZBWp9CDGLsMUkyHIUDMYRA5yPDIBW4HAVpGPqe7bjtxxjw/YAfdu0+u/h4F3PLcx962c2jD4JQBS9aCKPwR9f3qL/2v/+/577v0UZTFiXT6RRrrTTZxUjc9vT9QAhC+DVa9Abqusa5krqaMJlOmSwXVHVFVZYYlckpjPGIxw893g+EELloe3yUVeisYLd7yxmL2Yy6cBJHA9FoYhYRjr73eB8FotJWFkg9YeIsCxOorKEoC2xhBMIauSS7uFnrERv7Y44MY3/uf/9H2rVb/wmOLydd8qJs2XFs3/FeOmVDkB0rJcFQBy2lbamgjRWvEd6KY0cwOWHwEt6NIYZAY7JNC1chkH3EpIAfBtq2pWkahmEApa5Cg5dRHWstrhAn55x8b7ShKB2FLdBWk4pMWRQ46wghYe7+xl+8N4xu2g8DaiwYBD8QfSAOI+wQdkmXdF3uuIzGGokxjMS0qEwII0QR5OKHoadvW/phoA2ROETpclUiS2SUkG4K50AKYvicRYjBR4ZBbjhqxPZA+ueB2oKxUp0zI5HjCsm48rK/mIeV2E88rERm42tfZUt//K/7+Z8fw6mf+bcSb/gLXN4fenyVh01jzOlTpA+RPgaavqcdiUPdMNCFQBsSXfB0g6frB/rB0/uB3nt5z+BHFR9PFwKDTwxeoMV+iPSj/towBKL39M2W7XbDdrNhGHox+Bjxfc8wSPwa/TDCWQJr9X1H3/XkEPB+IHlxliF4/NCSgnQl9G2P+t1/5/+aYwwYJ5m9NZLA7EKhFBPRe2IfpBSrFNpZiklNUddUs5p6vqCsZtiioLAWM9Ly8nihzbYZV1uQunhMGKOYzGZMKiHM7O0tmEzqUZdpLPclxeA9TdfS+56UszSvVSX1ZEJdOBaVZuIKJmVJqTV6BJqVHhkUo7c1KWLG5spdovJVh85SoRNvO0oJIaz93WsKUEOSrWzMSHLOY0friyMj1zAm5Fc/rEYAfmfAGan8/EmPGIWQDrJAURBVog+Rbgg0IdLHRNtH1uuWZt0QBml9CUrKyjEGopfWdYOQWlKUZxhSJmotxPqx2AJCNJeGzYyJCRUT282aMEg4mUJE5YRVSpAmP4gthcjg+7F6qTDO4VxFUVUoY3C2xFiLMZpSyXuSES6H+p1/+/+UIeOc4LDGvBCbYIwtkg/EwaOSYGfaGtykxtYlxaSims/QtsY6MVillMS6MeF72R7apsX7QIoCZRmjqWcT6smE6WzG3v6SyXSCHmvHcVxlstJ7uq8y2NIxqyxT55iWFaXSKBJ259qs0AuVVhRK+prUmH3m3Xb30qEymDQa7GigSYkx5TGHTLsod5AF/EcZLLww2JePXQb84pBk50967K5hd2QFkUgXItt+YOMDfUjCH77csj5f4TtBhoY0SKEoRFIQg80IpJV3cFQCf4XfjmXvXXdDTHKmDCHQNBtiCOToIUnns1VAjOMz9bIIgheURyusdigrfGptDMY4lLMUSlOPtyoYRTQK9dt/5z/KxmjKwqGNFAGMGS8uJ4gQh4E4BGmBVhqMwlUVunSYuqSaTjGuFg6BFW7n7g+OPtB14vaTjxDEYJXVTGZTqsmEejZhtrdkMp/iigLnHKmX4LsfBnrfM4TwMwZbTWqqomReG6aFY+JKCqMxeSxljjFsdrLy6rGv6kpyaIzVXj6EKyAefudN82iw7Egp43uTHw02S2abEbTj5e0eJfjh1Wvj8XMGm6UY8ic9dgtv9zXmhE9CLl93Peuup/ORpvNcXqw5P72g33TEmOhjR0xjxXA02DjStnZJcUoZrd2I6WaSGvH4lDEpYmPCxIxOgRA7yReytN4YwCoxZvHYgul7LyXcsQR3JeihRgVFbR2FMtRadrdoxMuat7/13XvFWOEamYTiIfMozZMTKYx9UOPjUlncdFQivaiUEDEy0p4RvSd6T4oSe4QwEIOsOBNFrNgohXOFMHmsRhdCwrjKPUJmGARkHnyQWnOMY536RU+9M+LxjDbCJ0273v4dkwoywjAbr358uDs3/NKpdkyxnzXY3Y+pl77mNDKsdsYMIyb54v3AlUd/ceSRJL0zffmFYmt/MqPdLYBdqJOyZPzCg+3YtD1d3zP0nu16w/pyTbfd4vtOKky70ui4ZQ99L9DjMAhaNHiGdsB3PX7oJP7sBwiB3A/QD+TBk4eO7BvS0JKGHnwHYQDfk4YOho7sOwheHIsS7Yccw1VcSwyQIipJscKEQApB3hM95pd+7XfvucJIl+NISNmprZAFyBWoIkqssrv/VjyH0hIiCPkaMfAocFYaP2z3PTFifYQUUIB1Bu0sxhVXpTf5RFFpCcOYcAXhJsQk/UbaWKmJayMx91ip0XBVcM9j8pZ3xjDSGBkrP5kxlhw/T6xGErSd7by8lSskQZL7komj5ik5kcaFaq25kvfc/Yz8YJZgYjRuMdrde2Ql5V9UnPYrjpfjctk5pNjSh0DbDbR9Jwlv00qF6XLFsO1I3qNyIocX1cw0ClmH0UBiFKhKR9BJ/k4BZhM6RnSIIn0aAjoECu3RaUClgIkBnSI6BcwoHmJSRKUESvi/KqUxqRqI0UPK4oDGp2SzhB9pbGU3X/uNv3RP+AUaNfYSKUTgVhInCaaFwCqea/ectdPY0kmbsnEYY7FjbTiPALIe9ajySLtSfiDEgZgjyiiUMWCkEU0aA5WUWwfx7DGJeNkwajspZbDOYV2BNQZnjSAWQl9GIdt9TImQE1INz7JjIGm5GrmqGUTUN8kNYawG7bzUy0aQs2CHsgpGCp9WgmykyNB1lM5Jdafr6NqGtmno+1bAci9cjBQDfuhHyp88LKUUYUTdrLUMw/CiBftLxw6q+zIqcIUOjAUan5CuBi/Zf9v2tE3D5nLN0DSokCAJBzXH0an4F6V4kCqW0RprDLURyilJktpCawqjKZTCCTt5pDIOo7KNJFwmS6igU5RmSjUapBHVnN2ClXxAum+tUVircdZKqFo4TCHdCeaXfv0v3FNZPGdMnuiHKyqguGLxmFLlesHWkq1Zo8dOVKUdZizVmh0ZYteTM/6M+BCRyoyIvqskM6NXNVbIFGjykEbZes/gPT5G9KgjUJQlRVGJIIceqZGjl1VjDCd8hZ2XzGMngxozdDmlgiOfDVJ3Vy95VoGcYPCDLFwEJXFWszebEPuBdrOh3WzpNlueP3vG+clzTk9OOD0+5uzkhPPT51yen7O+vGS7WrG+vGR1ecn64oLtakWOAWsdwyiDuWvoyzv63VcY55eP/FIMuzPYLuQrmKrtOpqupdk2dJstoZNtWYWIHn/mysvmKKGd2u0Gch9skvKuUhlrpbu6tPKsrRI1dqtBpX70wtJWovI4r2KUntppiaGl1ekFpqvRxuFcSVWUlFVNUdWU0ym2qjB1hS1L1F//X/xfcs4ZbWAYOkIYxphUjS4aSZZiFDU8NfIqrUaXBbYusWWJKaY4V1A46b/RIyTGyJ2MQdRUQi9gso+RrC3aFVg3wVYTJtMZk9kc52pR7Q5BWOk5kZSiKEqKqmQyogtFYXE2UVhDbR21sdJxGr0sOivXaqzCISiBG69vl3zpscNCHrh4APnHuMCS4NKldWilpErXNqSu4dmTxzw7Pmaz2eC9pywLQojy9/nxb0Ti2F01T2t58EYbyqri+tE1jm7eZnLtFkVRMJ1O0VoGlXwl6vAVxy55TGPyNITIqo1cblvW2w0X60tWqwsuzy9oV2t808nQjhBRWRGS5AdDDASSxP5KpO2TuBKKOPKbx/bxorA4rVExon0Q4w89sbsgecHghcicUKN31VfsPU22pfAcxnAmvtRNYV1JUZSYoiBXjmzH9njAvP3N37mXUiBnwcZC8KJjn4SgkkMkJ/Gwu0W321oxGuOk89JYaaFm9Fca0biXNhnJNiERci8tJXmkC+64hkHctk4GlbKgA8NAGDFGbUb6ott52EK0Esyu+KCuaGo5iQePUdpVMlkC+SsvK9eZyVeqhCAZ/65TdhfLKqUoraPve06OT/js0/vc/+QTvvjpxzx5+JDV5Yo4CMsoDgHfdgxtR990kqT0ktDsEhuBB8VYfNvTbTas1muCMhSl9OHvPOvPhiRjOKZ+PtZ9GVrLSZhu29bTdB1N27JtGgHz1xuGvocYMSmPiU0mJ2lTSTEQc5RetZdieUWWHgulsM5SVNIdXRUOZ3ZqkEKUj0MnMkVjOCmhoIQSu1wiocimQGsrDZjGoYylKGtcIXhsPZni6ppYl1CUqLIA5zDv/OqfvZeCFx1630McUDmik5RVUxJDSEmAcqXGARdaEHltrZRrrag2c8WpHCtmwzD27oiiX8xjLJd3yn0K0TeXvdiMAcQQBdDOgBnLdtqa8fsdwcbi3IgbZ15Q05QQPhKMFQQgJ8FklbqqkoESWp0ZobiRoqiS3FirNVZpnjx8xGef/JSf/PhDnjx6SLu+JHYNoevwQ0+7XXN5fsbpyTGnp885PTnm+ckzzk5P6JoG33USqyYxDlLGWSN6tCmxbVoen54xmU7JWf7eoizxPr6IpZNUw6TtebSk8XjZYGMWNta6C7R9T9v3bJtGwoFtCz5I8jw+qxSj3KsYCcRxCIY0Oe4WuzxPhTLjsygrYehZJ21ByFavcyL0DSqOlcwUII99WmOOkDPCzbXFKLsp6jLGOIwrx1atkqKs0WVJqipUWWJshbIF5u1f/q17fuiIwxb8FhM7TGzRscGkQEh2RBokK9gRFlAaZwoKU2FtMbbBCPS162KIyZMQLxcZBdb8gIriYZIPsnWQR6QBkY2XznDQEFQmGlClQZcOWzqqqmJSl1RulBAa46CYdwoi0guflUXpUiTQregooCx6XCA2WwrjKJTFRQUhs101xN5DyFycHPPjH3yfH33v97k4eYLfXJDbNaFdcXn+jLZZ0W5XdO0aPzSE0NK1K1aXp5ydPuP89JjN+SXNao3KUVreSeQU8GEgq4RxGlUYNoOIV9SzKfViLjO0UiYlyZk1pWja4l8gEVddHUkEKrRh8IFV09NgaHpPs5XKVr9qSJ3H+IzyERNFI9bniCeOqo+ZbKQFW2YzSCOhsgpMwjhDMZGu6sLVJC+kbZs1+Egeeky/Ig9bdO4xDJBarI6A4OjayPwL0KKXawxFWVHXM+xosNZWuKJGFwW9VihdYHSFpcS89u637kXfi0BaGoXQRvJDykDSAlFcZXkJq/KV1pUzGqtEAVtHiVcIAcLu3xLHZu/Be/LYchNCHAc+RFJCWnmVMMutc4KTailSaGtFjKJwFE4ojKWTJG/nZ/KIDOz6hVJ+gQigtDQ9IsZtlCAKhoyzjtI6jBK17OVyRvQ9H//kh3z/D/4Fzx4/QIWe2G0Ztmua9Tnry3PWqzNS8pSlZTGbsrc35/r1Qw4OlhwcLDm6dsDNG9epigrvO9pWWEuZiA8Dm+2atm9wzjCZTrFFzXq1oht6ylqqht7vGPgiEKKUgtxdeSox1B2sJVT6YRhoup5tzGy3Le12TAqbhtwP6DjmI1ES62H0qlfatlrifskbhLcBGeeMVDJdSeEqtHJoFIUyOJDnHXpUtyaFQXY0JJwkC6In4ZdDaTvCmZqiLqgmJa4upAHAyvAWV4ooYDDSz7UbQmjuvvPL90SSQgY3pCxt1BFDTpoiexwRqxJGRekCNfKw9fiaJmGzSFWaKLqgOiSUjygfxFB7T+4HBt/jo9ST/dh4lpJclGwNBmscCpEaUkYI3WVdURQSO9VlJTxKuCpwxKvkTkq6u8xZdoOMzmGsvChpSSeLlKcGnSO+a2i3a774/GP+5b/4p5wdP8GphG83xL7l9PgZz589IfQts2nNm2+9zp07t7n7+mu88ebrvPbaqxxeO+TWzRu88sod3njjLm++9Sb7+/tUVUlMnm2z5uLinG5oaZo1wffCJMtgcaiUWW/WkBP7+/tCwRzJ9UqpsQNXYDDRanhJwCMJRNd3HZumZd0Htus16/WadrtlaBvSMIwizRKWxDx61it2v9yvHX9CCERC6q+LirIoKcoKawoMoj3rlHCSVfQQBmLXkHwgIzRU6RPUGFNiTYGzJdo6UqEwpcXVBa4qUM6AVejRWE1hpEw2Vl6dBk3GvPf+1+5ZLXKMsmJFcjMrA2RqNVCYjJa5NmMrr4gasJuDtSNhR+lGkEY20ZOV4oEnDVJF8UnY5mkXx+ZMBNFZUvIZWokKjTYaZQ1FJV7VlY66KqnKEqd3FQGJ8Xb97SJwJq+NFit4ICLiYJXCKQQ1IEMc6LdrTp494Yv7n3D/ox9R2kzsG54/fUxzeUa3vSTHgWt7c95+8w3ef+dN9o/2sM7StFuOj5/x5Mkjmu2apt0Sg0cpKU3WVc18MWM2n5KJbJoV5+fP6fuWFEUgT5MpVUFdlPR9yzB4qroWgbWR1QaJFAdU8pJn76p9o4R8zCJl37Yt623DuvOs12s2qxX9dotvWrL36B1wP5Zdww57HhNpNWbtSsnOVoz0v7J0lK6kdCVWW5G+TxmHtLNn35OHntS2Y+IrvzOlhDGWoiipiimlq9GuIJYGW1W4qkJZR9JiV9oZjHWC0etMUWRKlbA64VTA/PK7d+/lOBBDL9WLMajPSuGMZlZIm0K2jqQdyRQEZYhKE5A+ctHcAp8DPnl8kq8BCeR9igxxwKdB6Im7RAKknqHA2OIqW9daY2wpMJAzuMpRVCWuEOn5qnAjKiBJ2c942C9NXdE7XQLG/nYNhVY4lbFETA48P37Ew8/uc3byFMfA86ePOD99hiNTWEW7WfHanVvcfe0VrFacXzznyfFTjo+fcfzsxdePfvJjHj18yPHxM05PTzg9fU7Ttxijmc2nVFWBNYqu29K3DZv1iugHTAKbDd12i9KKvYM9prPJiGlryQ9SRJMJQyssp9G7qlGBMSXpMBZUoGXTDWw3W9rtBt+0xL6XkiiSHOUQCSmM0qYjeK9lgaecrqC4siqFj6qthAO2lBxglNU3KaKjJ/uO5AdS1xCDl2tG9CSMkVCuLGtcUaJdAdWUoppgixprK9GcQGFtgTVWaJ4x4FSDzT0m9ejQYf6T//h/ee/W9SWWQN9cQhog9jTrcw6XE+oCNs2WcjonKIuqp+hqgi0n2Kq64sIOKhL0mDCZTDIiytAlL5wDq0hkkaoZt+rdTTdGenZ2rbyCMQi2VJQFVV3jSgkHCmtx2oyZvDCLQgj0fU/XdXjvryAhPWotlM5RqYDJEZ0Sk9Iym5Q8P37CJz/+gJ/+5APazSWkjof3P6bdXLKcT5lUJd12w1tv3uWN119jGHo+/+xTjo+POTk94eTkhNVqRds0dG2HNTJC6PzsnJPjY87Oznl++pyYAkojvOC+o+tams0G33cUIzut1gXWaDEWI/S+h198wWRaoXJmfXFJ8gOTuhrHNYlxubEiFqKUsZu2FT5rzNKh2nWEviMNg2TzL9XuU0wiKLcrTCCyS1IJFFVC58SASiOIgMghKUwGNyqS4wdS35KGLf1WdpiYPForylIw210p3RgnGgO2pK5n5JApbEn2EactTsn96JsOmz3XF5GjRcHRsuDGQY369J/8P3LMhpAc/+i/+ef85//490hY9g6vM5st8H3Pugn0umLQNcFWFPX8CrYolDQvXgSPMqNg2w6+yIm2bUUG3FjxJIMUIBIQs2ilYgowY7nVCdxh3BRblUwWcyZ7C8rJRGiFZUlZlJgsHAdh+Xj6XtrR8yhYZ4wRY60qJoVl33kIfpyy5xk2Gx4/+JQH9z/B5MjF2XOGrgU/8Nord9Ba4/3A4cEBR0fXePjoMZvNmu1mw9Nnz/ji8QM22w1+8DsQj/l0zt7+HkVR4n1P3we2vmOxXHDt8BoH+/uUZclnn3zKs2fP6NqO+XTGfDanUhOmiznlcoGZzTF1xRABY3n/va9x69YdtpuGo1fuUE9mV0NSiqqSBr2Uabqe1WrNettw1vScnV9weXrK+vSMfrUSzmqIY/IrmGuLjPZUWip9SQPjzDRblhKWIVN2tHYY7QQLziLWoXxLarf4Zk3qtuSuI4aemAaslQZCUQSqcGOyltB4IyX9sigIIWCtFoQpRenRM4Zf+/bX+dbXDyhMZFJVaJMx/8Hf/dY9lztmFTh6Ht3/gPfu3uAvf+c3+PbX3+S3v/V1XjnaJwa5EK0ihBYTOlza4sIGkzumeweiQpgjhdHUpcNqQREKZwX3C5ESqU0z9rErLUmWsdINK9WgsQq10zooX+gzWSVlXzUSjONYZPCDyI7nlOTntRLDtRZLYqISE2eoS8fF6Qkf/PB79NsVpc189OEP0DmwnE+5df36uD0qFoslVV1x/PyE45NTHjx6zKf3P+fhoyesVmuGbiD6RN8NrC83rFcbtpuGGBJVUVPWNZu2pes9bdvhe0/oA74P9NuWFDKVKyltgTEKHz1ZK2kNSaKGvTk959nDx1Ta8Nbdu6jCUdQ1ZVGMUN7Iw1W7aoe0Rocs8vixHwi9FDFUimKwSUqyCohj3Co8VPlqnaUsZUqMNooUkqg6CV1lbBiM6BjIviP0W2LfQBwwiPyTNpmy0FSVYzqtqeuSonCj+nliUidOj+9TF4HSdNTOo8KKdvWUWeV5+/UjfvOb7zA3KyoaFjVMrMf83/7Xv3PP0hP7NSZueeXakj/z7W9w+9oM69fMc88btw556/XbPPriPidPHnDnaJ/3797kV966xVGdiM2G83WishUzV6JjJjQdNoEaAgWaUhtsFkRR2lmcYHxGJhlKeKBENQ/5qrX0arm6FLxyJOlI/CrQW4i7qlgvpeBxezPG4OwonJYTLgjVrV2vefTFZzx/+pjSZj79+CfUhaYuDHuLOZPJFG0M146OyAo+/fQzHj99xsnpOU+enbDeNtT1lPlkxrSaMZ3OqcuawpVoZVivNqwuN0QvNf2w4zRkBMYbIkZruqYnh0xpC6x1KJvpgzCrdpTNvml589W7lNpy+uQp7bbBzheYopSqGFzFs1KXF90HKbyIEF8MY5Wt76UwtIMcR0pmMhKrOmsxhZMF7l6MDUiMyj5hlAPdlcCiKAFF34LvBfpUCa0CSiWMhbK2FOXIEVYIvIVCqQGrnvP2m0f89p/5Br/6jbvcuTHFsiYPp6T+Oe+9dZ071yvKsKJSA5XxOHrMf/w//417KkeGtsFpuHm4z9QpustTllPLVCeUb1jUJaenT3n3zdf57m//Ou+9fsRbt/d4986SN1+5xcefH9Os1+ih4dq84q2bRxzNJ7joid0WEz2102CSgOc5Ssql1cgtFbxU7ZKucaXbQrYm4yopEI5VkYwixkwMmb4frjBLo4SxVVgr1SSlMSlQ+IbNxRmPH3zGybPH+H7L6vy5dC1MK+rKjUhJZm9/n7Ztefb0mPVmxaPHT1itVty+fYfXXn+NRObmtetj9lyxt7fHwcHhmDDu1Myh6TpsWeKHQOwDJKR/zZX0bU+OmcIV8rkqYpxjiKJZNZ8vuXl0k6Ht0RmGpuGTTz7F7S0p64rJpBYocFRzESRBKn45ZVo/CBfZe0LfE7oe3/TkJIQmpUFbgzalDBRxQr43zqKtKLj4hEzWUZrkPSglRZqURKLI95jYEdoLCFsMXhJZFSlMZlIYFrOaN169zbwucAbIiRxXvHoz87vf+RZ3bsw5mGquHxS8++Y1lpPI488/5PVXjrhztGCuMovKofCoPGD+wf/0u/d8KrDlnHbTM5vWpL5hXihKAybuZikFbuwvuHvzkKnqKOOGIoi7Pjycct6uOXnyId/9jbf4nW/e4bt/6i5vXNP85rfeYH+WuTx/SN89p+uOqQrPpEyY1JKGFpszpSuoXMnqYo0iUarArJJQoCgmFNUcZSuGZIiqICjLEKBvPW0zoLKmNBYdAi7DzBomVmFCB82aePaE/vI5zcUp7eYcQs96fcp2e8k7776FKSRmvbbYJ/YDz54+4umTR6wuzygKgzaZi4vnfP7ZT3n44DO++OwT1ptzYuzph57B9yyWc6yzI2ohvUzaJ9QQyMOAQVG64kqLTO0k0y0EhL/qI1RFTV3VVEXFdDobKYci+Xly/hyjNUdH12TWAyN5PkHyGTUkcg70qqPrW3LvSX1iaALNpiUjA5NzkVDOwVCTk6GqK2IccJUjG0VQitZnsDUhGZIeiGlgaBtCs4Z2RTVcYrpnLPSKu9cdc9thmi1szjl0hu9861f4K3/mN/iN99/m199/g/dfu86yCFj/jHdfh3df3SNdnlP6LXXaovrnLOrE+ckx88ketw9vM/ORQsmIVj2ZYf6P//7fvdfHgmfPL7l//yGvvnaXOASccRglxQNjHCpnrFbk0GNSh1MBqzxOySynx+fnvPHqdX73z36L6zOLy1vmtaYuNNcOljx79ojL8xN+5Zfu8lu/8U2+82d+jbdff4W96YTTZ0/JoacuDYXJ7M9KlpVGJ09dFkzqGgVYJ1RF3zekocMmYbzbnNGhpyRxMK2YFYapgyJ7UtfgN+dcPv6C85Njnp88pVlfcnF+yt5iyrvvvM16fUlRWKZVzeXzc9arFTFGHj9+RAgBYxSry0suzs+JKTKfTZnVE7SCtm25OD/j/PxceKNVRQyRpmlkJ4wjpyJGtJZEEIQFhVYkNbbqGAllrl+7zo0bN3CjYFtVVtR1DWNjYNO23L//KUVZcPPWLYwrpDqZBTVJY8dFlzNtOxDbiN8Ehk0nur3eE2JHUWjqUmaZ7e9PMaoHPRD8lhQ6VA6UVqOjDPGb6QvmumWhB6qwZhLX6PYpt2aRv/s/+l2+86d/iffvXmc6tcThkr254c//a7/Ga7f2sLmjKDyTieLa4ZRXX9ljsbTcPLrFtJgzrxdMqoJJ6VjM53TbwMc/ecTR/g0OlhWRyEBiyAHzH/z9/9m97//4c/6f/+//D+sm8mu//ltsNj3rTYdzU4wpabues7MzisKS4yBEXVG6woyVJlPPuXPziL3KoHxDZRIqifjFcjFnu17zxqu3+Rt/+c/x6sGCmVXsTwtevXVEHhqePf6Ma8sJf/rXvs5vfvOX+Po7r3H72h6WyPbyFKcTLnumJnJrf8rMeNrzp+ihQ/Ubcr9i5jKH85KJS8wLMKHj8uQJzx99ztmTx5yePOPy7IzoBxazCUfXDtFk9pdLtqsV+8s9VITHj57w4YcfslguaduWJ0+ekDPMplMWiyXz2Yy6qFBKEUIceTVaWpWToiorrLGEwY9tOpmYooQzRTE2JkqRJGZJHuuq4vbNW7x651UO9w9ZzOdo9NgWLbJOCuFaPHnyiK7vme/NWR7sCVklQx6z7Aj4bOjbQGg9ftsyrFd0q3NCc0nqLrG5o1SBvbnDmY7t5il7M8W8UlQmQHeJ9S25XfHqnuE336z4zfdu8hvv3eGtw4JpPMV2x/w7f+df5+tvXsf05xwdVtx6/ZCbtxfcvDnjnbdvAS3K9CgXyHoAG9AFtD5hzJxpfURRL9HVREJBV7G3uMEHH3yG97A4nKOnFXY+YzAaM5sv7v3Df/wvOL7oWG0Ct2+/wXLviLJeMpkd8vxy4NPPH/Phx59weP2I6WxGTPHFTcoKHyEZzY2DOS73mNBCaCmcEkZ7SGilee3mEbO0Ia5O8Otzsm+YOMWdG3sU2vO1t1/hzdvXmBhPnSOv3TjkYFGzOn1GbTK//O4bvPv6TX7p9ZvcWDhmJkDXsH7+mLnLvHpjydxlJnrAhC2bs6c8+ewjnj64T7teMbQNVisO9pZcO9jHqMyN69d49MUXKDL7iyVPHz3j8aNHLBdLIW5nGbW0mM8pyoLtZsvp8+dsLtZ0zZYURBCiKivKsiTGyKSqWc7nI8HdYEccsqxrabycTl4gGIXwcwtjuXZwyLSeopSonhut8ENPs1nTNlv80BNzYDabsG3WbNstt+/cZrqYjdWvXSgrHQx9syU1DXF7yXB5TNqesldHDuaKie2xaUNVDdRFz9fevcN3fvtX+a1f/wZff/M2Ez2QtqcUYcNf+a2v891vHPDqEq5PMq/sG+4e1dy9MeXtVw/YnD3AxC3Rb/C24+DalOuHM4zy5NQBHmUT2uZx2JmCogJVsty/IVWnMKAqTeoHynLC6qLnk/sPOOt7Ol3gdclFFzDLo1fuqXKJT471NnB+sWVv/wZdBz/+5AGfnWz5pz/8Cd//4CNee+NNrt+6TZ8yQ9ZkW5PMjG2X2DYrlss52XdUTnDJiCQArp4xm+3h1xvC6QMqnajrgsoZlIqoNDAtNYfTEhNb5gaUH7DZszctmdcFb712i/fffo3Xbx5g/Bq6S964dcjepGRz+oy7N/f55tfeZl5kTGjZnD3l8Wcfc/Loc5r1OUPnyTEwm9bcun7E4cEeVVHw7MkTtqs1t2/e4NnTZ3z26We4Memo6wmz+RytFX4YpEjQteSYKLSldiWz6ZT5dM5iumB/b0nlKjSawsn25sqCqqooq4rZbMpiuWQ2mwmR3IoRL6YzDvf2qMsJy8WCxXyOGjsBCmcZ+o71xTnr1QWbzTnXrx3S9g2bZsvt1+5w8+Z1NBk3dncYlYmxJ7VrcntOuHyCDef8ud94l9/69lv86W+9wS+9ecito5LN5hnXD2v+0p//Td574zaLIrE/0bx9+xqvHy2oUsufeu8Oh8UK7VcwbFFhy6RU3DhakPLAdH+JSqLUna00AszqGt/10jlQVuN0H9lhismUAeFDL6/dIPue2K8gt/TdmsvVmsl0yeePT/m9nzzi2Sry+LTh0fEWc/f9b93rPWybAKrg7GLNDz/4iD/43g/54Uef8eEXZzw938r8aGt44513MPWEPhcUixt8+Plz/rN/9E/Zn0156/1form4xJYV1pVcXDZsm8hkesB2HTFZsShEtx6lZdBFTkJwQTFsN+xPKqaulOwe6LuWg/093nzjNamqhJbYrVC+oSCwP59z/WDBjcMFjoF2dcbzpw958uA+Tx5+xurihK5riD5TVyV3X3uFSV0xrSsuLs748Ecf8LVfep+yKPnss8/xvWdST7DW0Hc9q8sL/OBp2oau61BKURUl07K+QiScdlRlwbSeslgsuHZwyMHeAXuLJXsH+xzuH3L96IjD/QPm8zlaKWIQbSmjxwF4WdqL3KjC6IzGGTO2RPf0XcvQbzE2I8MPM5Dou4Y7N28yLSsqoymARV1QOs833rnD3Lb41QP+1Ps3+dX3jzhceJZ1z/4scvN6TVUbjg5nfP29N+g35/jmEhsGKh1Y1Ia7tw6YFoHsNxiThLiUI7awJCNTfUKGiEW7amzPrjDZUpoaLaAmWpdgSrIqCEA0PWVpKY0mDi0hbkH3dL6lj5GQDT/8+BFPtgueXmYePtlwtkqYr//Kt+95nwAZCmeMAwxKGZKuWHtDUdW4wrDenPHs2RO+ePSIR8/O+b3vfcQ//+F9Hj5d4buB+XTB3vVbFNMlq9ZTTPbR5T7/9T/5Pl0o2Nu7SfYdXUpsgqLD4pWjDZCCIraBSlfM6xk+jEPsbMF0PscWTvifYSAMHSqK6vN2u+XG9WvUpeHk6WPOnj/j+bOnPH78BU+fPKZtNjJ6dDrn7ptvcHCwh4+eR48fc3Z2zsG1Q/YPDjk+OeH05BRSxntPs204Oz/j4vKSlJJI6ADGGkpXMHEls3rCwd4+1w6ucbB3wP5ij+Vyj4O9ffYWS+azOYvZjOVsxnI6Yz6dsZjOqMsKa7RIsOdMHgLRR3zX024b+qYVHYcYyEnmJAgMGEmhp+0anDGUpWN9ecl8MuHNO68w1ZaZscycZT7JLIrIwnkOJ4Gbe5qKFTpeoNIlOm3J9NSTKa+/8gqlUfimpTJ2nPgoBSItQ5IIyROSDBkxZUk5m+LqCaaYoF2NreYYN6FQJYWusBQYSnR2oBxKObJ2RAxJJxIbiAnfelZnF2ybNZ1vSFrhqiWbXvEHHzziuD9ElYcoO6UPDvPu2+/c08gqF0Vr6XMCIdpOygl9c8GNvYp3797k1duHXD865OnxGfcfPMOrCVFVbNYdJxcb7HRJlyybQfPhTx/z+z/4jP/8v/oegQWv3H2PIQ50qqCzM7ybsE6G733/JwyDQsUSkwrqaoE3BlVUuGpCNV+KWl7eTYkZde+1pq4nkBIX52ccHz/l4vyc4+cnPH36lIvVJdZa5ss9Xnn9LtpZLleXxBR5/OwJg+95+5238SHw6f37XF5ckGNivVpxenbGxfnFqFjjSSlTlRXLxYK9xZL96YJrBwfcOLrOwf4hi/mCxWzGYjZnMZszm06ZTibMyppJ9eKcVjXTakJlRUusNI7COiZlJdJOozq1IhO9kIWUysQwEMKA1pEQemIYMEYIImrwvH/3DfaKmgmaMkVKHYnbS+baczRzuLjBxAaXBzQRq0UUxRQ188mCftuilYGYR4RCQ4qEJE2pIQm/QxcF1aTClbueLIvWBWDR2eGUQ2NRSUjyOY/NJCM5P5lETAPb9SUEzdDA0CWcrbjcbFFuSlR7HJ9FfvTTMx6uLV4VoB1aF6h/86/+1axsRTskQpTSp9PC1CoUTLPnlaMJv/3r7/D23X2m9Tgfyi34/k+e8Q//0ffY9pbSTdhuLqjnBbbMzOYTTp+f03eJWXXAtDrkzTde463XC/YO5yRruf/oC3768cecPH7Kn/1Tv86f/tqv4BpRO4wzRVSWTe+5/fqbTJcHXGxWO043fmhotxtiQATL+pYHDx7xk49/ysnJMc+ePWO77dg/2Ofw2nUW166z2QpJZfCBs7Mzrl+/zit3XuX+/c/4/PMvaDZr6Dyb1Yb1dk0GXFEwX8wp65rl3pK9/X1mkwlzLUqNdT3BuRJjZCifs8X4b0marrpEEQZcBobg2bYNbd/TtR1N27DablmtVmy3G4yVkqbSmbJwuMIwDD3d0KKstM2sNw1ow3y+T2kKvvPb3+E3vvnrLIqpqPdMLTFtqVTHrAwM26ckvyKngYRHW422Bb215OzQylEVM1JkLJVnBr+laVekGFFeOqur2mBtJsSeGBKgycmQkxUsPFtpBcoJQZcTqjAkC9FCMKNAXeuxsebyfGCz7tm/tqScFETr+Pzphh//+Jjvf3LCk1gxhEzygUJbzK994517m6YRQHk3Kmjs1yJ4FnnL7/zpr/Mr79zG9GcUqSX2LTHA3v4tPn98yvOLFh8tppzQhUjTD8RscNWcut7D2Cltn3j85CmffvEpH33+kB998hk/vv8FT08uiMmgVM1suo/KBVlX+GrCF8dn/Ivvf8iAZb5/jaRkDpQis9luOT55zvOTM84vVjw/O+PZySnn5ytOTp6zWrcYV3Dt+k2u3biJj5Gu6zg9O+PZ02fcvHmTu3fvst22/PSTT/BBdPg35+dsN2uGvqd0lsViwWuvvcbBwT4HBwfs7+2xmM6Z1VMmdU1dTZlOp0zqCc466ex1Ih9p9TgCyjhRBx91FMqyFGVpbTBGGgdF+Le74snGNNC1DSEOpBRGQbqI9x0i5WBE+icEGDzGJ7721tssq4pirEiVxhDaBuU7lB/QeZwlkRVGl2hXE7MMmda6pO8j9WQ2ohsidzr4YSQ5aarSUNUFKge65hKiJ8WB5BNpLAHjB2LsCKEnxYGQPclkcMLi83gyBqf22KwyP/nJE370wec8Pdny5LThwbOW73/4hC8eN6jqgE2OoDNGZzIR851vf+3eqtmgKocny9wmENHg5Lkxz/ypr71OlTtmdEzIOGXBTMnVIY8uPZ8+fkZhEyr1LOYVh8sFR/v7zKsCqyJOe/bnhr1lyZAyzSDTs4MPojGqDGfrlqfbnqdD5oNn5/zo4ZrH68zloFi3kZA1RVGhUATvWV+uaTYtF6uW7bbn8nLD8fEpp6fnXKy2DCHy1tvvcHT9BvsH19hcNjx9/IzT4+dY47j76l0qV/L08VMeP3yEM5Z2s6JbX5CCx1nDwf4eN46ucf3gGrOyZjmdsT9dsJzNmUxnVNWEejKlrGvp+Cxr4fWOdEmUxbiJTFw0I3fCaoxFCCI2YWxGa+lsCN2WMLTk7Il5AB0ZYkewmWQzQ/IoLUw4DRTGYFXG5YQjMq0M146WFJUha4XTmUIn+vaSdnOJsUpCKWtRO5K+m9G1iaHpmZQF9aRE60TqtnSbS/rtmtC1EtOmHpV7YKDvNwy+kVFGUebtJt+j+g2knkSkT54uKy77wCcPThhyxXRxi8CcdVjwz3/0gB98csxx43h8YfjseeTz54HLoSDYKYMp6ILMtYhJmhjN3/mr37nX+wG/G8E4DMKqso7aZG5ME7/y7utMVI8dtkwLKyvb1nQUfPTFEz797Avm04pJVbK3nDOtSma1nNf3F7x664g7Nw555dYRt2/fQpNYTEvevPsqr9y+gRrbV4bBs1qtePb8OeeXGzSaqiiIvuf58VP6zRqS5/L8jCePn4zqzpmu61mtN5yenXN+fklWmhs3b3L37hvElHj+/JSL00vOTs/IKfPKnVd48403OD8/5+HDR8JRbTu2mzV+uyXHyP7+Hq+/dpdbN25SlVIqnc/mLBcLppMFdV1RlrVAVqX00RdFiXPF1WldgTGlEHCseC0ZoAdZRWmPGZUAdR6JPVqRCAxRmhQjiX5sWCyqAo1Mn1RKuFMWRY5C7i7Lgv29BdP5DK0ymgi5o28v6dpLYuhAJWF3GWkdil1LaNbkoaHQiUIF6LcMzQq/2RK6hjR4hm1P7L0M1EuZ5DMpaoiWOChytFhVc7H22GIPNzkkmgVBLzjdwH/6X/wzPvr0OSeryPc+eMD3fvQ5P/roASeXHcnMiHZK1DVBV2RTjE2jiqyl/JxSFA/79/+tv3ZvUpXMpxNqY9ExUQK1ceS+oWbL199+jWuLmjw0RN+jrKOY7vH49JIPP7rP5WZLVc0o64ppPaGwivmk5ObhAdf3lyzqAp08hJ7SKt56/Ra/8v6bvPHKdV69ecC7r9+m0pnUbTlaTPnGO2/y+p0bFNljYsOkgEmp0US2m0vaphGd/ChVpO12w8XFBWfnp6xWl8yXc27dvsVkMqFrW87Ozjh7fkqz3bK3XPL2W29x7fCQTz75hEcPHwKZi4tz2u2W2PfMZzNee/V17ty5Q11PKMuK6XTKfL5kMVuKiEe5M0yRaDJG2sWl0e7FKXRJNSpDyrQdpaQ4q7UQS9SoJabHIWvd0LHZbggxYAtHHps1NS/ko9JIryTKrIAYRNV6PptzeHCA1hmrAjoPDP2avlsx9BuUzrJorIYc8Ktn5P4CHToK5bE5kAdP7HpC35N8JHuFbxV1MacqJnRtIGfH0GlUqpnPb6JyzYOHl3z6aKBT+/Tscd6VPHw+8M9/9JBeLTlewUefnfHsfOD0smG9jYRckFRJwJCNlYkxZjefy2JsNRZEIjkFzL/31797b29SczifcffObfanUw7nC0qt2V6cEfyW6aTicH+fsqzY9oFsJ6wH+Ocf/JT7j55hinrsMZfmRJJnUVUcHSypnSINDanbUunM7aN9Xr15QG0ifnOKiQ3z0nL72h5v3rnJ26/e4r27r/DqrSNeubHHqzcOuXW0z82jfa4fHuCHHoCqqoSV1DVS57885+LygqZteOXVV6jrmucnx3S9yJQ3my2TquTOndvcuH7E6ckJn39+n+12zdB1rNcr/NAzKQru3LnD7dt3mM1mFK5kNpszm81ZzJdMJ1NcWaC0Qikj7CUY+XO7PjPpeICXlQplS9t9zWk0nJGuZ8SKiSnS+56+7wXvNGMLzCgOnVMa9f+lRT6GKOR4LaVhVxbs7++h84BWEacD0W+JviWrIH15Ksv0cxKpPUUTcEaJYo8ypKQJXjEM0A+ZGAxKTxmS5sHD53xy/wnT+XVcdUAfKvpY8vkXZ/yzf/kpP3488OQy8flJy08fXfLJkzWXQ8lFX9CpOdHt0aeSIWowE5SbkE1FMoXIRxlRFZL+fYsxhdwjJQw/8x/9vb92b68ucSmyPj0jNi2zssYAm80abx3HlxtsNWfvxh3MdI+LQfOjz57wvZ98ziYYlC0pjJMhOVEa3Q4WM64t58Lub7YQBubTCQfLCsOAZcDpgPIdhcncvnHE0XKBS57Ybkm+YW9WcbCoWEwL5pOKvm3FW2lN4QqKsuTZ82NWq0uBoS4u8NHz5ltvgYIHDx+MkFRChcTBwT6vvnoHawwffPAjLi7OUQpWq0u6tiXHyLX9A27euM1sNmdSTzg8PGI6nTGbzplOF1T1ROboKqSfauTfgnB6yWOryWioMn70xSSdlEXfIWcpVyN2OsrlS3YdU5ROXy3SSNHLaKcUZZq69GDJKWSXjHGWwXu0syyWC5xOaJ1wFlLoiXHAWEvKMv0FU+DKipwG0AXYGuXmKDvDU7IdDI23DKmkS5YeS3YVP/z4Pv/pf/Hf8sXxisve8OD5hg/vP+WzJ+cEuyTNbhGLOYMqaVTJoEu8qwhuQp81fbbgagmV3ISsi7HrxBD1OLHOapTRaGUxuhDm6UhJNf/h3/zOvYnVLOuK9fk568sVWhu63nOxbjnNBYOd8MWzMz68/4jPji/5vR98zMePTtlES7Q1KEelFJWzFEZDGJhUBdevHTD0LXZc/YvZjNmkoLAarbJkmHHA6cSkrkTaqG1JoScTqCrDpHJolYledLbarsUPgel0yna75fGTJ6y3az76yUeEEPj2t7+NKRzb7VZ6rMaJJt2m5e233kQrxcX5GZ/89GOMNvRdS9s05BQpXcG1/WssF0v29g9YLveYTKbU9ZSqmlKWFUpp4tj8eGVtAGhRkFG7gv7uSOPXEd9S0vosnldhtMVZNw5IfqEiqYzBGs3q8oL1eiVifGTUqJAuM9AUCgghstlspMuiKPDDwKu3rovOmTUyQmhUDArK4rOlDQqfHT0FDSU9E4JZkNwenz5Z8Q//y3/Gg2crpvu36LLjxw8/5fd+8AM+/OwhDZanlx0/eXDCyTayzY5UzmC2j54uKaZTdFUyaEWXEkPOBJUZciZK7IPJdtTyNyhrZLyRkYmcagyn1Ch6IrczkuKA+ff/xr92T4WASQmjNKv1FkxBFxJPLzccR4ubHxCV4+Riy5PTFR7Huk/0PpOVpbKOa9OS64cHHO7tEb1MnTk8PAI0ftTXX+4dcHT9AK01fZB5ttY59g6vYeYL+os1p6dnIynEUtUiSRRiout6Tp+fopThxvWbFLbg/mef8eDRAz7+5Kd4P/D+L73Pq6+9ysXlBZvtWsqpfctms+H6/gHXDg94/OgROSVOT06ATN+LQC8gBntwg/39Q/b29pnP50zqGZN6RlGWMp91Jwk6yqS9ODRaj90SVydiqDtRspfeLroCipzF6KwRqU1nxXuLUiRsN2uRGBrpg2Of8BX8qI2mqit677lcr/AhUJQl+8sDFos9bFHQ9p7eR5IpSLqmjxY3O+D3f/hTPn16SbRLqPZZ9Zr7j075L//rf8H9R8c8Pb7go08f8Ps//AE/ffARJ5fneBzJTukpiHaCm+1jZ0uoZiRboIwhG4FIhzgwxAGlISRPzuMEdRJKFTL4zohYniimy4LV2mKV0FslLwClkuwS/9u/9Rfu2ZwwQGFLzlZruqi5aAeeXGy4jOBKEVBwo/BwjAGrFXuzmlduXuPVm4cczSbsLxZMpvXYEBiwRYUrJyTl6ALocoJxlm7wbIeBzgfRgEOPWrAaYytMURJ1pqgrjLV0Q2DbtKxWG6x1LOdLTk+e84Mf/oAvnjxmGAZu377J7Tu3CdFzdn7GerOmabajpqzizVdep2taurbj/OwMP4hCeNdKp60zhslkwtHhDfb29lgsFkxqga7c2P4i8apYXVLxFzDYUbZy511hDB2kgCDt6JqUIzH0ZEApJR48RaqioG0biV1jwgeP54Wwhhm1HIxzzGYztDEMwTP4gEqW6WyJMgWbpiUmy2Rxje0Ajdc8Ol7xwaeP+IMff87nj8/46NNH/PBHH/PBBx/x7PiEoevZW8y4fnTAcl7jKrDGMgyZrs+EYDB2QlnNcdUUW0yoyppy7FK24/RtlWV0gEhvStXOKI011ThfTWHMjh8BVhsxVi3e1To7Sg8kUvSY/83f+vP3TAyiE5oVZ6stz1Ytj05XrPoB5ay0foceQ8KZTKUzNw/mvHnniDduLrm5mKB3RGUf2DQNXe85v1jR9InGJxqfudy2dEOHqUomiyXaWkJGujxPL2g7jzYlEU20iaIUXaxt03G52uB9oHQV2+2WDz/4kEePHtEMPTdv3+TWzZuEFDg7P6NpGpq2ATL1tOZg/4B5OeXZk6fMplNOTp7TdzLbtO9ENr0oSqbTGdcOrjOfLZjNFtTVhKIoRDZp5EgzdplmJbHoC6P9KoNl9Cg7g33p9fxCzU9EgiS+VaMKoHAWnIyfGmdF9H3LWEK4ip0zsG1aJjMpYMScaJoOUoGxJT5k1tuOpvOcXjZ8/PlTfvrghH/5wX0umkRSJZeXHauLDVpp9uZTrh8u+do7d/m1b32dt1+/yd685OhwQV2U+CYQ2oxVJVZVVOWEupgwKYUQVBc1lSlkMSWFijJgUCUZIGdQWAzGFVIAMQlrM9aIoJzRFq0tJju0KnCFRVsQIRGP+Xf/+p+7l6PIYvY+ct70PDlb8/DklDYmCmfRKWDTgMsDLnZcmzpuH0y5vVdR5oGwWWGNzJVVxtINkT5BGxXHFxseHZ/x7HzF/QeP+OLJI7J2qGLCZdPz2cNn/JN/9n1ctWR2cAPshIADV2DLKeiSpvGsV1uabcdyseTi/JIPPviQPgTsZEI9qSnrCoC+72mahuA9zjoODw452N9ndXHB6vISZRQxBo6fPSNdDZ5IlGXBbDLj8OCI+UwogHUtu0oeG/20MjjrcNYQs/85I9T6RRIl/0n6137Ww74w3rxTXMkJssyDyCnK1mgE5PfBE3yga1s2zYaoxpUzygqxU05HBpZUdSUFDF2RszQjtsPA+eWaZ8/PePTkmM+/eEBV16QQKQvNYlLy6s1r/PJ7b/Ir773Be6/d4hvvvspepQnbC0o1sF8VHEzmFLpgu/Y0G482NUU5EaMtK+qqxugCbSxkRfQJ72WYXR5vhc7jwh5HrRoFRgslUkkmgMGI7KrS2ELL8O48xrB/79/4zj3vA+3QM6TEuu3w45SX4AMmV9w82OetWwe898oBX39tjztLy36ZsXkgj2oii1lFBgZlabLjbNBcRsc2F7RJ08ZIUpY+Oz5/uuL7P3nIDz9+yk8fbPj0acODM8/j88CZL7gIFV+ceh6dDGw2QG/wG8/mcotSmvsPH3L/0SPaFKlmU2xZUE9qUsqsL1e02y0WzcSVTMsSneEnH/0EU0g36Hbb8vz5KXt7+xAzfoiUrmQx32N/ccBsNscaIWWPg9exVvirejdJJb9QqH7ZEHMWb5mReao/k3+N8acc0soipjYqVKsMOohYrvIonbBOM/iB1WZD27Z0vhf92FExRwGMw6FFh6GkrCtyivgcCCpSzmqyzijtKXXPa9drvv3+bX7zl1/la6/N+fX3b/Pt927y+rWC/cJzWCVm2jPRgamBuQkshg1VDBzsH/Hg6XMePF+RpgtyPUXXFapwYA3JGAagi4GtH2iDJymEPxA9QxYuBNlgtaN0BVY7dNJYbce5X5HCJJxNJDxOQ6kVJkbM3/lLv3XPENCIt7ncrunjQFGXTKZT5vM9Xrt9xKu39rmxV7M/cxzMa5azKbPJnNl0j/lsKd7FFvQ4zprAybqni4qYZZaAVjKWHpKo5cVEyiIROZnOyGjWTc/zs3MePjnms4fHPD8+Y2hb+u2W1cUFpEzb9zx4/JTnl5fgRH6zrGtiDJyfn7PdbMgx4Zxjf7mkciVn52ecXlywf7hP20pV6/T0jNlkJuPufaAqaxbzBXuLfaaTKWVRUlW1dO+O8xv01bikTNJfNtjR433p+KrX5BDjVUq4rXr8XhKSMTEZGWkpZbpuEK3Xrhm1dcdO41Hz1lgrqMCo6ujsmF0rqOsaYxSz2vD+26/xjffucvtowbVFyXJScDivmdVGxnPGnrpQTApL6TQkTxpayjDQdgOpmLJNlvvPzgimGPOS3cgsQ9JCfo+7GbdJ5KNGIfrxmo1IarpShFMYW8ezTFKR7meR/bS2oi4n1M5iU0JDoqwKZvOavcMZN24uuXV7j/2lZTqJvPnaHjcOC2ZVYFplFrOS2bRiUstW4EyN1hWYgqydDDDreplneiXUrSicpSoNsypza7/k9ZsLbu4XLMrIzAbmLjMziTIO6L7DqoTSmZACrR9ovKcnc3qx5mLTgC4oqynayIPqup71ak2MIkBRFgXz+RylFWdnZ0wmNcvFctx2JQaMUeZSgcApdpx96py0iO/metliFJlQQpdLSTL4/18OtZOr1wKHyRh2USQEsecUhQ01m87Z399nPl9SVTU5Q4iiWyXq5vJ9GimiKWWZWYYIDIdug449i0nFnRvXuXV0jUnp0DkzqUvqSc2knjCtJ0wmNUVVYgqNsqBLhassyRb02ZC0Zu/gAKsVcejJviW0G/rNmmazYrPe0DSNTO72Es7EMPb9jffYWospinF6kEPpgmwcCUNSWpJwDCkbjCpwuqCyjkmhMX//3/rL967tz9jbq5gvShZ7E5b7c5RJDMOWG0eHFMajQoPTA9NKOJwpG6mG9NAOmW2InG47Hj5fcbYZiKYkKnkIhdWUhWVaWd68Oefm4ZzrB3P25xV705LaKqZlQaUVahC5zHIxwznDtBQc1vctyhhWzZbLTYPPCm0cxooXGoZBprOMqn7TuqaqajbrNSfPTzk8OqKsSpptS9t29G2Lsw7fC9d1Op2ynC842D9gNp2LJHolOlY7Y71yWSoJHPNSBKsQ4blf5DXyKGWpxrm4WvQYxNFIqCDKf2NHrbLkKLTEbuhpu54Qoui4RhHVU+qFRhk5U40xcI6BunRUhaF2mklhqK1i5jRVYcgpURhZoEIUf1G4yCRCDsSoaJtIExTJzfjs8XN++uAJHoUxlqwkBk8x0Y8j7mNK+BAYxsKNDCwchU20QetR7E9rwd/HhZavpPFlTEBhHaXJlMYzMQPm3/vbf+Xe/l7FdGZRqqcoNbP5hHLqqApN5TTTylC7RGkyzhiMtgSvaLrMZhvZtJF1ijw9W/Pw+Iw2GIrZHiHL9MHCagqrWNaWb759i6mNOBXZn5XcuXnIL7//Lq/dvsH1/X32plOmdUWXI2Xp2F9MWUwrrFW0o/Zp0we8hyFGUEHod+OUF8bwYzKZQM5cnJ+zbRtu3LpF13VCsLm8xPce5xxh8OScmUwmLBdLDg8OmUwmuMJRlqXMPBihKDGu0W5fglb/KOP8udeybHkaEYTe/V6xVlEvzznCmFSlmNFGxqF6H9m2Ddtmix9EhlOG7UmZ2BqRX9cKKsMoSZqoCkddOmF35cDEQelE7qlwjrIoUEYTcqL3gcEPxAwD4JUmYek6Q58dLQV/8MFPeXJ6QR4NEDUaXc70UZALrkZKiXfVdoSoxkWlEN6FUrJjxeBFZCOLvLweJxFNa6hMx9S1LKsO8w/+7X/zXlGCMQNKB5SWWDaFQGENpdFMS8fesqYuJWO2rmTbJS43idOLjuOLDSdNx/NNSxsNqppj6znWisyiIZJ9z9t373BUKZRvUHHgYDHh1dtHlDZT6sysKrl5eMid27fYu36NWzeusZgUqBRIydM0W7ZNy+AjXTdIP1Up2rY5CoPeDwNWa+q6xg+ei4sLQojsHx4QguCux8+OKYuS+XzOerUmZ9jf22M+m3FwsC8TTIw0UhorEyJ3K1627TFR/1J8Krjqy4iAvCe/JAcakuh/yRR0MUSllKjZZFG61kZJS05KosUbRVGm7z1nl6est2uatiXEiI/hShoTwBhD4URPTOuxS0ApykK0zpazmsKASgHrrIyNR6pLIYu0ddSOdRfYDBBViVcVZ6vIxw+e8d9+70d8/v9l679+bMvyPD/ss9x2x4W5PitvZlVWd1V3V5uZESUSEAUBEgGJEkWJA0gQIA4fBBmAgkBAAPWgB+W/pEe96EE0I063hj3VNVVdVenNdWGP2245PfzWiZvV1EnsjIh74544sc9av/UzX/PulqAc2jVkZUhFPXGaZ3zSxJKHykBAhFiMke9DCUBcKWE0RD8T5pnkhUVBCOKQCDgdWFQ9nRtYVgOPNgHzn/5H//6n2sykOGKN8OdjscOxylLZiqqyNI2ozaUs+NR9n7g/Bm52M1e7nneHgaAdttugqiVJizNITpEcJrrK8Mcf/4hFHsjzhDWKy8sFTx5vaCpN5TR1VbFoa7quIRCoK41RgRxncvQM/ZFxmJhnzzR4lIK6s6QkVkO6rB9rJE+ahlEELZSmXXQYY9htd+y2O+qqllRimum6jqdPn3Jxfi52Pk7cagS3IKlAilIoSqEkuWJ+mOn/oAFw0r4tYGn5d9KfDkH8c2OMTMPI8Xik78WA7nAcGMeBlIPADpFFmnPGB4/VjpTh5u6Ww2HPOIpZdExylCpdct9TipEjOYtsZlYa7wOrZUvbNGJWnIK00KzoJEQM/Zw4TJk+WO4Oke/eHvjVb7/hv/qXv+Nf/N3v+e03r3lzd2DODuqWpDTJCBcwZwgJDqMUsekH/gtKK4wtgnWnkyZGKKZ2OUzkIPpcInWUsCZT6cBCb1lUM5sucrnRmP/rf/TvfWqMHK2QSTFD0lhd4UxDiKlEFUOMiWGO9HNmiIbDpLg9TNzsBwZliaYm2YZkGrAyx07BQ5xYNJY/+vBH1LOY53ZdxZPHZ5xfLMjJA4LpNFqJ55jKOJvR2RP9SIwTh4LKn8eZaZhRGeqFYw5z0We15RIhs+PhwDzNRRfA0C073r29pj8e6dpOCpQQWS6XPHr0mNVqxWLZSXuo6AxoLb93COEBJSWiyUJhVyWynsAo+QRIKRDAeZ4Zh4H9bsf9/T03Nzd88fnnfPHFF/z+t7/l97//PV9++RXv3l3x5o1IetZ1zXqzelj48+RB9MLZHXYcDkeGcSSmiC8+vCixkJI8ELqmoV0syl1VLJcLtDY4K5gPZ0UD7Ozykmwc+97z+t09X76645e//obffP6WX3/2ht989pbff3vDMRn6qAnKyUWRSdWWrAxRKXxS9L2cDLmsTKVERVLUJ0UsOaeEniUIZT+R5oEcRnQOD6JylVHUKrBgYF1rLjcNTx+fYf6T/9W/86k2GW0SKUdp3CqHyTUqOwEqGIu1jpQVU8hEHEE1jMly38/cHSdUsyDomoAF12CbTsAZOaDijEmepxcbltliNWw2HWdnC1yVIc+StxUfKq2VWIhmT/A9/bBjGsRYYuon5mFm7mcUYDuLjx4/z2LzWKpsYwz9sZcUwVkimYuLC77/7nvmaWa5WOLnmRSiAK+rmhTFA3e7vX+IYsdjL14DUfCryEgfitLKP3ycFmwqJm/XV1fc399zdXXFm7dvefvmDd988w3v3r7l3dUVd7c37HZ7UoL9Yc/9/S37/T3DeBR4Y1ULasnIgt0PB/b7Pcf+yOzFFTskUcyWqC6vyxjNenPBYrXB1Q3GVsQYqK1luWjpOnFfH1Pgdnvgm+/e8evff8Nvv3zNu9uJN7cj28GQzTm2uyRYS3aFqm1loaKdtLFO6USSUbMMWWR0bIrsfFUJEyPl4pk29xBmcpglIM0jOcyQvKija0WjEmutOOsaLs6E/WH+j//zf/tTCnYSEs5YrKkhaSGZWZHB1MqQYsbPiYQl4hiD5XbvuduPTBiwNbbucI3cjBxjsXOcmceBZdPwuGsE4L1uaReWlCepZkuQksmNIswzMU6Mw5HDYU/fC0rrOAyMw8w0TIKe7ywxRVKID6qBKotbX388EGYvkT5lHj96xDdff0OYA6vFSjoL0yzHV0wcDkfevXvDV199xfffv+Ld1RXv3r5lv9vh5/lB6jOnol5SHj/MZU+LNefMNE989vvPuLu74+7mlu39Pf2xp3EVi27Bxfk5z5485dnTpzx5+pQnTx6xWi5IwXM8HspmarDWotD4EOn7I9vtPbv9Hu9npiDDWlWkMVFgrMVoJaPrcWCxWMjJRaJ2hq5taCpHyomh7+mPM9vdyM39yO4YwK7xNES9JCACfEEL3CcrizYyRJHzpSimZ6FVPaQmRedWW0PbipiGMUaK1ZzI4wFSKJwwLz4YUcyatcriWqkUZ86yWrRszpdcPj7H/Mf/i//up2E6kP2ISpIvkiPKZlSVSc6L1Hew2LlYOM6eaQj0x8zdNnO3T0xlYRulhew2idKzyoKEnxNonXm8mll0kaaDrnVYwCgL2pKUJZYbb2IiTJ55nEQseD9Q1QtevX3Hrj8yk8AqurqBImI8TRPKaKnwK8dnf/87WuvoXIPOsO4WfPPlVyQf6ZqO5AP3+z37w4F59ozjyNBPRJ8IPjIcRw67Pcf9geg9pIjTmsbJyWOd+DKcFuipt3pKG+7v7nnz/Sv8NKNylt5wt2CzXPH88RM+/vAlP/nwIz588ZzHz854+aPnvHzxjIvlhiob7q7vIGQJIFpEjsM8cTwcuLm7ZZwnej+hrBE3npwxxuKMZtE62tpKFJsHGiOdGZPFIMXVlmW94JwFK7Oga9Z07Rk+KA7DzDAHqGrmnPF5xhFxSmELQ0KhIYmTukaRQ3FwNwllJWoYIxQnZw3OyPeZrLE5EaYDKYocaEzxwXtYGY1xDlc3VLWhNhP1MtCcw+JRi/m//W//p586nXEWnNHisGyE0oERkIfBYpNFeU1OkSkGxpi5HzJv7j1Xu4loC60hK1QSnQOFyO2EKEj3s1XDgntWnVjdGzK1leImJxlSRtmq6JBlhj7N7I89w+gxznF1c0c/ToSUAU1TOdHd14oQxRLIuQqV4c33rwplR6rxtuv47tvvyFlR1w3ee1BwfnHJBx9+yNNnz3j6RKLd4ydPePzkMY8fP2K9WQsaSok8vQ+BbrXGVu+NRDjlssVzAcD7mdViKTywxYLlcklX6DV119K0DdoJOdE1WpiFKYkWmdYsuhXGOkIKD7BCjXiiXd/dsh968YTN4vyoFDgt6jFt46idQPOs1jSVRedYPBIUVeV4fHZBi5FTtW5xbUfEiTFdiHg0vhwmRgkw59SGe9/dkHrhIX9HgOkqy8+tKye6Y06M8cigUmaeB0II+BDJKKxxuFoskZwTPETtHK32ZD2yWFuePH+EbpqabtHRFIMNY6U/Ju9AKqS3osKsxDRXWUN0mkEFDmli0mJCl+L7ZvE8CyZ2nmUXyQJWjHNEaUcobtMiaBwhideTSuKdcGogS6ogN+N9R7P07mIsDXQlKtaoBxeZeZ4BsTlPpcXivScmWQwxynOuVms+ePGCjz/6iJcvX/L85Uuev/yQ5y9f8sHLl7x4+RHPP/yQ8yePqRdLktFMKTBOE7EsTF3SGIAY5UQ5RdxF19G0cqyHFDnMIzfHHa/vrvnizff87ruv+PtvvuB3X37N92/esRtGlLMs1msun1xStRU+eaZ5wEdhHqwWSxpXk6MsjlPRJxTuLEl2OqVZ7+9XCAmFfP/Qj2ijSXoi6glTZzbnCx4/PaddNBhjoSimSxuqDE4eLqkTTtO6hyuBDhkVZcyqEoJrVYLJ0EjP2LgOZVqU6XD1imZxTtWssdUKbEPMjpAcKVcMfeRwmJgmj9Za09SO6qFyPLVygCzuh+KxV7hIgM+R3k/cHHZsp55oZWdJ+0YW6zhOjJOYLcco/PZpnjGuIekaTIXWIouUU7EGDQEVPJSW0cMbURZtWasPLZOYEiEGtFK4yoGSBUsWuaGcxf+LLHSTeZ6lB2oMOUcRY6sqjLUMw8DV9Q2vr674/vpKPl5d8er6iv0wEDLopsa0oh+13+8Zx5FURrunaKOU6LjGKO3B7XbLbrvj9u6OV+/e8v2bV3z1/Xf8/puv+NXnv+Nvf/8b/vbv/zV/88u/5W9/9St+9/kXvLu9ZZgmJj+hrabtWqpGqCIUlXFXjEdyMYnLJ3O4U2fBi7+vKgtEKTHHkNtoiCFJ7usSSQeSCigHrrECxikjdVmoPBRS76+yUX7wUMhC1VE8vHQCFeW0JUkdZLTDuppudc7y/DFnj55x9ug564undKtLmsUZploQlGNOGh8dkZrtbubN2xvM//1//+9/6hwiyV0AF0pDLmggrcRDSiVpYMcU2A4H3uz2fPnmjte7CZ/lyM0ZcVOMEIIgkaTJLpOMurI8vViyWopVfdtUD4p7OcsosAidQlLMoaQE/UA/Ttiq5urmluMw4oPA7Coniiu2cgxDTwiBpq6Zx4nd3R1nqzU5ZZxzZAVv3rwVo+UiLmysIIe32y3fvnrF66srrq9vuL655fr2hpvbWybvCVEWZkqJ2QtjVyTj348YrbXSY53Efn0aR/rSghr8zHEcuN3e8/27N9zs7rna3XGzu+d+v+Ow3/P2zRvevn3L0PfEEDBaC85jvRT2bIqo4ulwfX/LsT8yzV5SrpOKpRVCotFKFBKNoXKORdexaBusUjRNjTWWp48vWC2chCLrMHXHfox88c1rdkMgKkfMxXY+S9vzh4/TZs1lMJJChJBKiqCwujgD2RrnhAKvjcE4R7XoqNsF7XJFs1hStR1V24lLojJkbQCNy5mqNkx5JBsw/+l/+O982tRGEELZlxlylgRYi76r/JUiTIFpnjlMA3f9yM0QGWPDGASpowoJL8XTHFxm01orbGWkCkwR6xzL1QpXWVnUiFV9aSmXSluREoSUOfQDh35g8oH73Z7jONIPExlF29RSRWtFP/SkmGiaBj9NhGmmcQ6jNYvVkhAjr75/Jd2EMrE69j03N3e8efOGq+tr7g4D+0Nf/K4Evd/3PXe390yzp20XzN5jkkSf9VryW6UUVVUxTdIv3m639H3PYX/gcDxwMhy+22/Z90cO40AqFb1Sis1yzf5+y+3VDdMgver1asWibWibBkgStTKEGDj2Pbfbe46DoLfkvUo0VS2IfmvEMdLK6HXRtjR1RV0JF2zRdXRtQ9c6Zp+xzZKoar769i3fvrkjm5qQtCDqlEar9wTIXE64UxoASG4/e3TSpJxlgytdzI4rAbvYCltVVG1DtVpj246qabF1jbIO7RwYS9aGUKxk4xQwtUU3Bh+jWCrHIJIzkEWAwSg5flQieDnWczzZlme6quL5o8f86PETVlVFVyjeckxLDvdwLJYrZwHzvro98vnrOz7//pa3dyPHYJiTZfSZfgyMPhKTjDMlXSrI+pQ5Ho9Cfy4GHPwgZ6RMhox5XwTxEBNKT/AHl9YSVb///nu+/Pprrq+umOYZrTRhjvTHgcP2QL8/4kyFMY55mPBToGtkanZ6WCtR/pQSSG4dhF/VCj71s88/45tvv+GTn3zC+fkZj87OeHZ5yfPHT3h6+ZhVt+LF8w/55Mef8PzxU7qqpkbj0DgSNYLAckZTu4rlckFbN0WfQfQJJD1IMmETj+uy8U/306C1RRcz5WH0HEdIuiVEy/XNnldvbsr3GMnAJF8TPYQfDkbK/VelM2KKFNOcIrOPTD4w+sDkA1FrojFQWagcqm6ol0ua5YJmtZTPV0tc1+K6Ft3UqKqCqiK3G0bVcZhr7nqD+U//2f/w0xxlNBu8J+VAyiLc4IO0HHSyggCPUsUa51htLsAuuboaGSfwJ7BDyKWgkYxXKcqIE9CGZBomn9kfjsKAnSa0Vrhi5ZOQiY0CUsqEkNgde+63e+62O+52B0bvmb20srSCqqpwVU08zdWNJcwzw+FI4yTiLFcrAN6+u6JpWrS23N7e8u76hv04SytoucRYcR5URQW7cpWAVBKMQy/P1YnHgbWW1WrFZrOhrmtyzgyjjFyHYUApha1qvvruG6y1PHrymHmeWXSCDHv++AkfPHnKo/MLPnj2AT95+TE/+8lP+fiDH/H0/IKurtgsFyyaWvhPiAxgzkKqudvd8/rdW0IQ55kUIpWVXP7UsDdasAVNXdFUlaCf6hpnhaPm7IIYHYchcbcbubnvCcnhk2aOmTkEYk7kFOTELFOsXJwmT1eW5g7THEgZfEzvBYyXS6quo1p28nHR0aw7bOOwtZgj21o+V9aQNYIA04YYDT5nfE7EbDD/5//lf+/T6IciayMWk2jphaYoc22nHCY5dChVnzGYqkOZFa9f79ntI6EyhJyIIYmBshJ0v7UW54yAOpwjmgU+ZY6HPbu7W7a314R5pKlrmqaRaUlKmJwBhY+J3eHI/W7P3W7PoR/wsUDg0JCTSAU1DTHHcgMVYSoLtqoxWrPebEg58+7tu4cm9jzPGGs4W6344MULnj1/wXpzwaOLRzx78pTnT57y5NETnj15wtMnT7g4P+fF0+c8urigKbnrYiEixk3TEKOYEx+PR2IUT4OqbdhsNjx59ozFcoHRmiePHvH47JwPn3/Ayw8+4PH5Y+pKlLg3bcfZYsGm66itZr1YSN+3mMHFrEXPisztbsf3b14zFonOFCPOSUX/ADwyYuTXVk7ATFVF1zRUzpIT1GaDD4bdYWQMipgtY4SQFFOIAhWMgZSF/HjCL5yK11N0lYJQi+aBtWStMa7Cdg1V11IvFzTLRYmsHa6tME7Y0a4SuyXjrCTiqgwejGP2Fp8iGCUqMOO4Z5oHIpGqa2iWHd1yRdOtqNoV1nVoV4m0jcqAMCD9OOGUojUanabSHLZYrTCii0DlLFXlymiuxrkGdIW2C3S9xuuO7aT4+y/f8Pk3b/n+9S27/YiPmpgFpqZKiy0hOzhlZG6exUQtlZQDJYp+zlhUaeVw6msooUPLDZajy1rLZrPhow9f8qd/8if87Gc/5ycf/Zhf/OxP+Ee/+Av+8Z//JX/+J3/GH3/yU3707AUvnj7n5YsPefb4CW0t5MQfpgU/jDam2IY658QSKXju7+/Y329x2jAeesZ+YC4OhWmacdaRYiLMMzpl2rph0UgvUvSsCsuATAjCJ2ucpdKaHOTv3qdiMkQQt/Ry31LGh0RMoLVFaUuIijkakqqJ2eGDIiNer9IhyO/hjklSA05u4CmJi/sJIqkN1mqapqZtauqmwnUVtq6ISonSjHGyiF1F5RxV5cQ/uPgIW6txzsrXTUXdNVSrDpqaaCqCbjH/u3/3p59qF+lWLbpr0c0C211gmgt0e4Ep/lg+TszhiM8zXmtS0/HdzZYv377jfjgyJrmp5IjKEYU44mljsK7GmBatGnFARKN0jWvWVN0ZtlozTRmiprWt6IvqSDKaOcH94cjNds/2cKSfZ5EcRyYi1hpcLY7TGk3XNIR5ZuoHtvdbQghsNmsBdS8WfP3V11TGsWg7wuw5W2/YLFY01tHYilob0jQTxok0T6iciPPENPQEP6NUkhOjkqK0qiua5gSSEdjjOM3kXBgMxrLoOs43G87Pzum6Tt5gYx48ckNKaCsN9s1yQdc2DwrbpkScnCluNDOZiB8G+v2Bu5sbdvd3zMMoA4O2xThLNkJQbOsapTXOOqyuqOsGa6WlWFULVLNiloYUISS8l9w7kennkeM8kPKMjR4VvQgopySeCtaw6ERmNPpQsBjSr1fOgbVEY1icXbBYblgsNizaNW3V0jpLY2ta1+CMQ2eNURaNhggplLRUz2QtjO6YQDeVkZ1SVShXo1wHzRLVbXDLc6rlGdEYhhgZSEzG4V3DMRre7SduhplZSyhXRmOdFW/YqsJWNcbVaFujdA3GUlWyuKq6xboWZRsyFfvjzLev3vLq9TumKTAHaR/5GAlRjqGYEkobsUF3JcI9VK7vI12O0h6rqoqQouAwkSaEq5zIF/kok5SqZtHIcXy2WELh0JPLxyTToadPHvHyww94+uQRy2VxgSnCbrEUmKdC0VjhVlVVRdsJo7SpG5qmYbVa8ezZM54/fy4aXh98wPMXz7m8vOTy4pzNZsNisRCkWHE2TPkEs5EOjgBLRP2lsk50OsrvL/klsvB8FF6V9/gQmebAPEd8SGQUyji8EjWWqDJRlcWmpe4wWlFsgUkFjpiTSNfn0oqkqNUYa9DF/tNVNVVTY7uaqmvpVkva1ZKm66gelB5b6qotWIkaYyrp0RaT7KpqqCuh77TLjqptMbbG/F/+1//Wp7auWZ5fkk2NqjqJqq4DrSH1qBRQWjEHzXZMjCy4Pmp+//rAm20i2hVJGdAGbSvRvK8bXLXANQtc1crCNfImny6rMpaAIWCyJwx7kp/QOpOy9BdDgkM/sN8fud8Kqsm5St7EJD2/uq5p6pqcEtYYkXmfZpRSDMPAarWibVrqqub29pahHx66BctuIYXTYs1mveH84hHn5+dcnJ9zfn7OZnPGopOxatu14l+ri88WULmKtm6x1pFzYp5mgo8YLfli5eT7TeGZtY0s3LZt6bqO1XLJosjLL5qWxjkcCO05y6go5YT8l8XXq9BPDscjr6/ecX13i08JbS1V26K0wqeINeJmoxTSc1aKyjnaWl5H1TZEJ4VuBEG9hURS8vVYOFk5wzxMpCRkQhkQazkV2g7rpNCT1lSFqR26bXCd5Kznjx6xKpq6rhKtgbpxMp0sghunbk/kNCiSYYVyDo0mRYghoZ1zLFZrlHEk5Yi6JmiLVxoP5CySj/VyQ58d31z3/Pb1jv/6s3d8fTMy6A3BrsnGoZw0n+tmSdOdsVhfslie0S7XUh22Mv51zlA5VXT2M5VVtLVjsVqBsdzc77i+3XK/PdIfZSQXgvB+jBGHb5Uz0fs/yCV9wayeRrCLxUIIcIUNqZSi6zrmeWaeZ1SSqVFjK5ZtK3P/1Uo8DDZnki6sVsK+rSoo+g05JoxSD5fW6kE3VaOpjJUctLhuL9qW5UIWZtd25eesOVuvWS4WdE1D4ypqawTdlmW8akt7UfrZsUwc5fHDaV8GwRQIHoWoeaCsxOKMmFOJ0Q+4A9Ho8ioSdCKqKKLEJLTVgpYy8tGUDeBzJmZ5FRnxaUtKoayVANU02EWHXS5o1isWmzWL9UqKKaeJKuFjYPITx3HkOA4c+p7tfs+2gJD6Y880iplejIkUo2SaSTTEdNXUNN2SOSi0q9FVDcaRtCbrjK4sWUM/R97tBr682vHrr6/45Rff8/puwquaKeuiQGcxrsbVC6p6Td2uqLoFrm2xTY2pXUFSVTS1pak1tQWSJ4QZ6xzNYkU2FVPIjF7k5/t+5HAcyBk5DlGkEJinScDB1kqOFwQfmssWrarqgVOktCYrqKpa0FQ+YBCwSOMcy6Zl0bY4I8dsbcUsw2pDChFTFqLVAuygMGcNCqsMVomyiVZiX1RbS13+fVs3rLqOrpbc1J4WOgpiJoeIU6IwacilUM5IR1kmgKJ1UIYsBVQkR70nqUxWsmhjoe+cHoK/kHRIis73wBW5J7JITxoJ0ouXNqSIXEhKEJJ4YISUCEBQiiADLbIxYK3QvesaUyCmVdfi2oakIZII0TN70Ts7Dj37/sj+cGB3OBRpqVKM9iNz0aedB9E+S94TQ0AvlkuZSBgLaFTOaALkiRRG/OEAGaYAN/uRuzHz+u5Isi3GVcQwofKM0qKblFIiJ2EokI0o0GldbnLpixHQOVIZaCtDXWnarsE4R1QaXE3CEJLCx+LqN82AEO3mQaZY0csI1ForZ0hBSIm8kBwzogc144NgHJ48eYLVBj9O5ARWaRpbUWmLzQpnRE3QlQVbWXEqjEWPVYB1Il1UlULJGsHbaqWxWuyMUszMs8AjJSK/tzlSyCyeJF0OjS5UEY+sigAxEKIvYhwFq1FSHqNFkXAqvgyqJJrHfmQ/HMQ6qKpwVrDCMoF8H5G1llYXgAkJ5T3Ze1RMWAUqBuFZlUFEzBFbt0RgmD1zTOTSesJaKa6AKUYZUpStrPVJ6NmUDZhRKeGnAe9HxvFIf9wxHLYM+x1Tf2A47Dju7tnf3rC7vuJwe0O/2zL3R1T0aFu5MtXIZD+TpoEw7ojDLXG4Iw4Tw27i7u7Aq7f3XN0eiIiIV+08FQds3JJDT45zETQOhNlDBBUTRFGCVkX6DZWlv2sytYN117BeLlisVtTLFa5bUrVLtKnxPjFNQXJXW7CXKdI4y/l6gzXinu2DpAI+CGUkA+M4cn5+TkpZwDfTRF05zs/OiCFK0WIsThlMktcay07OpY2kEJhcTkl4Wd7LIlOC/RUTOFP8BmRRKpDpUIhE79ne3vHuzVt291uSj4TZS8TwhePlPcrLQs1B0GrSaXlfaj3cN8kRiEF4bJP3hBTxKRMUeBI+P5SZ/43HCc2asjizmNljp4CZPHr2aB/AB1ShemPEpr5uGxabDZuLS9rlAlNXVF2HrQUMhDYkJYwCGc0L/SjHSPaRNAfiPBGGkbk/ctzdst/dsNtes7+/pt/ecry75nh/zfHuiv72HcfbdxxurjjevONwe8X+9hptSg6ocoYwkcYdcX9N2L8lHG4Io+fu5sC7t3fcXG9RaJaLlstNzbMzx9Ol57zqaV3EIiSyymnpD0ZhQ+YwotOMObW6VMYZqK2idobVsmW9WrJar2mXS+puQVW3ZAz9NAkMUQkYIsdImGeM0mzWa+q6JqXEOAxMkyhXzwWVdTgcipiG5LfDNJEyPHr0CGsNbSWW91bJyUJ4z93yJaKewNjzLAs+BDEqNlnefMljRfpdjnnE6qiU65V1TOPI7c0NN1dX3N/eMY8jMcSyBnOJrpHkA3GeBb+RT+g0UUA8WSblLAthmibGaWSaJ2l3ZQhZjIYikiL8w4ekAvJ5jFFc28dANXjc6LFl0UqET4KltQZXVXTLZZn7V7TdgtXmnNXmTFxnTEXSRiJrNiWRzuSYyD6RvSdNE/7YMx32DNt7tndv2V6/Znfzmv7+imF/zfH+HcPdO/q7dwz31++vu6vy+RXm0//4f/ypYCSVYFHjTAoH4nQPfiINhu9f3/Ldm3uutwMvPvoJv/iLv+DnP/2YP/3pB3zyfMPzR2tmXTEOnmnyGGrKIFGOtDwLGkxnUBZnFI2F1kkOW1khqmlrSUrLtCtMBO85HnvmecZqyzhOaIUcg8BqtUZVjpSE3jKOo7zRGfw0czgcihiGwtWVQBFRVMYxHgcuz845X21YdUtqK/3heOoA5FwKuCB2SAdxVHTOUTWNjD+1pq5qnK0EXJcFdO59ICeJhtYaSYcKimscBxkwlDwyZTlAdQpkH0jRo9NJk0ty10gmKlngOWb6vud+v+Pd7Q3fvnnDnCNTTkQFri3etmgZ5FgZzdZVRV3VdE1D17U4ZzEJumxxBb+ao0RHHyOejM8QVCZbC6bGF9GOZrFgtd7QtB2ubqSjUMQ9YhDcR0oiTZRiRqUobo/jyHg4cNxvubn5Xrhr+z3zeCRMI77vmY8983Bk3B8Yjzt2+3uGw55+t+Ow26KVEgyhVlmiX55QfkDPPXoemPqZm+s7bu/usNbwyY9/xF/96Y/5J7/4mH/85z/mr/7sI/7yT1/yj/7sEz54vKHSCeGIJaEaJw/RYwuF1yJatEbJRMwa/TDBSkmq2hAi0zRLiygEjHEi0GZlfGedExpFJW6COQlgOyVpNscYmYNnKobGpnhlETP98Yi1htVqQVVJwaa19DtzzphikMHpGJtm5n4gDFK5Om1oCzVGASkIBjjMkqvmLDX0qY+ZYqCtazbrNU1dE7xne3/PcS/eCslLepBSJBZBkPd9VzGjAx6mdyEE5tJbFRGNjDEGq1VhBkgeLbG+/FvZTtImOz1XksXvksJlhc3gsrD1dAqYFEReVWsR5IiJtqrZrDcslmuqqsZWNark76L04hn6PX2/ZzjsGQ5bxsOWfrfjuNtyuL9nd3fH9uaW/f2W4/ae+biF6Yj1PSb0mHBE+wEVR9I8Mu7uGHZ3DPtbxt0d5tP/0//o06gCXgeSDqgcSONIHSJ+P9PPLW/vB64OPc9efsBf/uInPFtGunpAqRGtE1W7oFYJkz3b3T3HYURXlTiCEDFEnM40wNJWVDnhlBQtdV1jbUPK5RzNSTjqfmAee7H00TBHzxRmjtNEu16yubwgktFZsb27I6fEo8tLvv76a4yxzEVe3tYSWZbVkuwDfho4Wy/x8yCTmsWKpu1EJlKXFpmX4irHyHDsGYceELFdZ2UaE70c4zFIsZRTwihIXrxw5/7AcDzg5xE/jYRJ9HVra8nThB9HbM40xsios0gTZYTVEVWWjF+JyAVZoXIRhpsnbg973tzccH88MIZZ8McRNl3H04unWF0zjTPLrsUZzaqrsQoqrVm3S9btmsa0GCoAUp4xNrBaWrqFwznpWlTKUimHzpaubumaJV23xjUrmm4N2uB9oO+P9Mc9IR0Zph3TfIAcEAfQQPAzwzhwv9+yO+zJMRAOe9Ym8sHS8riOVH6LS+IJFvLMNE+keWY87Mh+xKmMJhxJaQAmtPLkNIsd+DDi+5kcNd5n2mbJjz74EZfnYvhAmMDPpCgz/IuzhudP1ixbTQw9KY6kNJPmiegnTEy0WtHoxKo2nC061ouWtqpwVmFNyQfJ6CzzalVQ/GTBW2bg8dMnvPzoI87Oz9HGcHd7yziOrNfrslhl+hVK8SVNd0iciqbC+6qdsIG1SJZnY8hGE2IgpsTsZ/b7PdudyLDnEvXGaWK337Hf79kd9uz2O+53O7bbe25vr7m7v2W7u2e737E/bIWSvd8z9ILg8n7COkH1323vuNvekbJMylKS4YCg5YR2JHmrIic5BWIS3aqsEHxH0U5SqtxDraVtpjXmIcdW0oQnybSq5McSvCNKRapKcX7W8vzphmdPFjy7WPBo1bKuNWunebRccLFYcL7oWHUd625RescyHHElys/TgeP+ju3dOw7bG4bDPVO/ZRr2jMOBaTrgJ3HTzPOECjMue2rlaXRk4TSLRlGZDPlUmEpxmsKMJh3RecDlER0GVBjIfsLPJ5+mhB8Dtat5+vgZi2aJUmKGy4m3A1irWHSOutKQJ1ScUWEGP2FDoLOaTVOJKMKq4fGm5bxzLCtNrcTJz+BRSQQW5Ia+rxwyMq1ZLZdUzhGTYE5n71mtVhyPR+7v7wvUTVpap3Gp1nI8Tt4znvwM6hql1PsjV0k7JpbG++BnDuNAP43CSFVCEhr9zL4/cpwGDuPAfuzZD0d2/ZHb3Zb7w5790DP4iTmKj0NIkVA2TsyQjMLVNVkpDsPAYejx8SQFLwAaVZgaqdBfTt3YrKRh65OMrU/WSaIMeDKzEOZB5RyVtWVYI33omDM+eWKZosGEUiN1ndhsap4+XvHB0w3Pn6x5dtlxuak4Wxgeb1ZcrJasupZV7eisplaZCnAJXAaTItPhwLC743h/w/H+hmF3Txx64ngk+x7tZ3ScRVXRD+QoRWxGCtS6duLIaA2VEupUioJTiCGg07wnTzu5xh3MPcRQckxFjCM5TczzkRAG+mFHxiNss4wiilHufMT7HqsTIivaw9xTq8RZ43i0bHm87nh21nC5sqybTGsitQpYZkyeUXEk+57kRyATS4WOUg/ymdroBwWVeZ4fKCqv37wRXKwr2gRlIepCXTnRV4ZpJCSR5DzluyElQorEHAkqM6VIP43MMWDrCu1scTc5cZxKxV4wu7H8+zlIdEYpwRI0tTBGa8E+WCcKKCBEzmbRoZ2VDTD0TMEXbQHp2MvJUEYGxck8KVDWcnN7y6s3r/Ahgj6Nu005pTRd3dAWYE5bRtcKxE8hBmKOZA22yjSdoltoEV6rE+uF5nxtudxYLpeas06zag0Lq6gI0vocDsRhII0DcegJx55wPBL6PWnqUX5C+Yk8D+Sph3nAhBmbA5aAihJdc5hJIYjoXfEy0CpTW0VXiaLiCduhiOj5uGc+SPKbpp7sJ0yOYovuLIkRZWbGecvucMVu/45MD2YGF8FMZEYwRmjWGiqj8eNA8iO1yWw6y0VnOe8cl8uaZQWWGZ1HVBrRaUKnCYKkEClIFyAUO3alxEhuvV4LPTsEhn4glbTh3bt3jINU34vF4mFUe0opjDEYZ4kk5iDFCsX8IpQrxkiIkTkGhmlkP/QPC9ZYYRLoQv5r6waNEjZxyhCl30gUzGpVJl2NqWico7GuTLikT2uMlfZb9EQF/Tiy3e85DD3jPOFLgz/9wYwLYk7MKeBz4u3NNd9+/47jOEhpVTj9qhSDlbM0laWuLHUtjuAg6oDhhEwwiXZZs1y3LJcNVa3QZsbomdYEuiqxajKrGmoT0Uzk6UgYdkyHHXHqCcMBPxzxvVzMIy4nGqOpdcbGQJpG8GKcrMKECR6TTkX5CeCUBNMQhcZuTaatjKAWCrdQK4Uehxk/zuDlidMkPc4YIzFlxnDEq5H9cM/rq2/pxx39cA/pCGbG54F+6nl7fcuvf/sFr9/dFKia5BwmzrgcqE2gNRFnIjZ7TJzQcUInjzVQVwbhA0ZRKSmCFDLJcg8Ipu39lsPhgC4CFsMw0Pf9A8AkFYmgcRz/IOLO80woIsv9OOJDAK3LrF1AJeMsPdzjIIK8qchiWjQ6g1OG2lgpltC4CLmfGO52bN9ccf/6iuPNPX7fw+jRc8BljcXQaEvrKhpXibpiXeOMlectUXfoB2bvQb9HaMUs1fccPD5F5hRBwxBlDOuDZ46BTMYaGQcbo9Ek2qamspblopON1Ehrrx+PjGEi5AhOqCtRZ0ISTp/RYpRRm0xFxOLRaaQ/3LC7f8twuGMa9/ipFxHj7T39YYcfRxnnqoQmoXNC5whloKRSIM0zKYjMlNaGOST6aWYMmTGk0kNSxYo0oHKiKkIcRil08BUpOgia5EWbKcbEMHm2/cC+n7nZH/j2zTW/+/wbvvjuNW9ud/T9TJwCN9sjX3z3hv/67z7jsy9e8+5qz74vYJUUCXGkcpGuAsOI0wmrc6GNBzJewr5CjkItHliHwwGApuvouo66adjtdkXzapQhwThyOBw4HA5Ya+m6jmma2O/3WGs5Pz9nuVpinMVHOTqtM+SiuT8Hz+hnxnli8gKIub+9YxpGYZtqjQqi9rJqOi5XGzbtkk5XtFHRBkUbFY2HJsiVtj3HNzfsX18x3GxxCaoEVVbSQkKzaTpWbce67ThbrrjYnGErh66sUESU5NKnYcEpNQgpMcXAFCMxeSm8tIi9CQ1b6EHOWEzOtJWjqQSllXKibhzNoiamwL4/0M8Tu2mij+lBCzZm4YAppbFF1SXFwHZ3w3Z7xXZ3xXZ7y257y93NFTe319zf3zL0B2LwxRrA4YxYFyllBDpoXLlsgV9aEorjFNj2nsOc2E+Jfo4cJ88wzkyl766VgKSMypj/5D/4Nz/NRTBDKRkgxKjph5n7Y+Jq6PjmauK7656bnWd3GCFp+n7mbut59Xbg1dXAF1+85e1Vz24AHy0xKgxQm8zlpuZ8ZXEmUVknB1KS3FGOPkXM4GNkCkGoGZOnrmvapsFYyTcPxwP9MAhtehAl7XEY2d7fs9lsuLy8LM35kc1mw9nZGVUlSP6UYZ5GskpsVit8DJAyTSXWPVZXoBRD3+Nnj0XRGIdThsZWpMkzHo8c77bsr285vL3meH3P8XbL8XbLcL9n3vfM+yPT7kh/u2V/dcv1uyvevHr9g+sV337zLW9evebu9pbDfi8/M8s4uWtFeEOKLsmUH5gERKJVbI8HfvfZ77jd7dDFRlSEoyvWiyXrlQDSF21L24i9ECpR1Y7Faol1TnLiDDGdDD0srjJUlWgHGG2J2dAPnkM/cTsO3B8O7IaBIQQGH7jb7oSbNwyCMVaigimMjgpXiQhdXYu2lvjYIjoCWlix0xxISmFsDVowCT4m5kmGUOMk+goPKd5//O/9dz7VyBguA9M8MwyefpgYvOW2f8IXryfuBstu0NzeHrl6c8e7V3d8+/2Wr18deXs9c+gj/QQ+OeZkmYOIb7QOOudp3UxXGzAOHyI+CZwtguhpZcUUE2OQ1pNOmdV6jXOO47Fnu98xzSLOMXsR6pimiRSER3V2dsbFhYgWxxhZb9YC4A6B2Qehn6eIMZpl1zGNA844ukq8GqqqwRrLNA4QIpWx6ATDbs+3X37F9199w+uvv+XV199x9d0r/M2O4/Ud++tbjtd39Lf3zLsjeZgxPqEmTxwm9rst/f5Avz9w3O3pD0dyTnz33Xd89vvP+P7b79htd6wvztBas1wtWCxaWbClNy0LNkoOqxK/+/JzPv/yS+YYBE6lxN+qdhXr1Zr1as2ylmLLOiVuNFa6CNYKRUXe68BxSjjXUFWutBdFRh5l8B522yM39zu+u37H65sr3lxfc32/42a74zhNsvEVQjMv9qPWWlzVivaYMWXBtoI3yIqkICQ58XzJXY2rUEWlJ5ap4DT7QmoVDIos2P/g3/kULZCI2Qf2x5HD4OnHyBRrbvpzfv35NfvJkvSS4A1D71GqIaSG4+A4HBXDHBm9RNcQZQJkiCxqhUkDzgTW6yURhz9RkMtxF5IiKUVIiXkOzHOAEFiuVhhjRFt1t+N4PDLOMgJ8mPOXfHWxWLJerwQLG4Jw+bOkNxqNoOckP27bhmGYsMZSVQ2VbYrfqyFNIkoxjgOfffYZf/0v/gWvX78hxsBmc8bT58+4vLhg0y1YLleSsqyWLNZL1hfnLM83nD++5NmPXvDi4w95+uMPefHyQz54+SEffvSSD1++xFjH27dvub254eLykk9++lPqzZKqqVlv1tRtQ0qle5zlFIopEHLitj/yr/71r/jm1Stc25RJk6DBmqpis1ixXq5Y1A3OGRIRpTNNK4TE43CUukAbYs7sjzNt17JoRbPAGM04zsRsGKfE9c2et7c73vVHrrYHru8PbA8Du35i9kK0FN/bQrnXCuuExay0iJQ0bSdfF0Z0ipnJTxjrpPORZTSfQRBsITENUk+o/F5+yiiN+af/wT/9dNdnXr/ZcnV1ZI6OoFt6r7jtI7/66hVv7/ZMwRJzC7YjuxrTrkF3xNkRvaHPioiTBTeOKO+x2VMZoewmpYi6ImLIRRU6ZGHFvn7zjvVyDcBxv5OpUUGDhoKsPxyPhFJczCeQdox4n+kWSx4/eYLBMPYjTdXglEUrjU4yVlQ54ecRYy3dcs0UMnXdiiS8liOxso44JGYfOE4T3717y29ffUWfI5sXT6gfn/En/8ZfYs4WLJ8/5cUv/ojzn73kF//9f4unf/Uz+OCcR7/4IzZ/9hP0h5fMj5e0Hz1l/dEzmkdnBJu52d3zz//6v2KcJ372iz/lr/5b/4Tl5RkTmcVqRbdcogv+IJfRKzkKpkBpJmrevLvj1Zs31G1NRvhVq66ldTVd1bBqW9rOijC0Fhq8LtOyEAKkyOxHTJGzh4SrDK6ryMYwYTh4xW7KfP9ux2evrnk7J26PnjHA5BMKg1aG2tbU1Slf1ShrWSxXaC2s3KqqWXbveWonac2cxN3RTzM6JgwZixK7IzQpiw9vxjD7SExIPny2bD+9e/eGMPZMw7HgSpUYQMyR726O3O49Plb47EQQQSuq2gmhMEiSPmlhZPppxA8D0c/4WejjSqUHxedc8pgQIUnVIA1zYLfbcTwK918r2bHjOHLoezn+i17CacGmlIkh8+TxY54+flJwAuKnVUps6VYU5JEPkeVqhTaO0RcZUcTKvq0b2rpGY5i8x7U17WpJ1obvv/+O1XrFxz96yQfPXohF0Pma5aMLVO1YPL0kNY7LD56zef4Eu14w6swUA84nDrd3fPvZl/z2737N7379G67eXfHy44/4oz/9ExZnKwY/g7Ws1ksWqyVG64IdhqwKdHKaCBluDyN/87d/yzRPuNoS4kzXVjx7+ozGCRHzbLmkWxT7JucE/OMc4ziI/66fidHL+6GtmJoQcLXDNDX9NHMcPIej583VLd9f3XAoVKUQM/MciTFjlBFGtK1Fa0uBKmqFUg9lrLU0VUXtKtRDt0YGKqeOjlZZwPEF66uVdIBOgn2z92QpLTE/+eDy02F/TZr2fPDskmVbY5REqt1x4naA7T4yx4qQHUmDcdA0gqbPsUxPiKQYmUfhU8XSEHYWmsrQdDXWOWIUS8d5lgiptPCODocj93fboucv49hpnsUDoBhQZESmZw5ijRSLnM8HLz4gZ2iamuNuLw0HsoxZvSj+Ka3w3vPk6VOGcWL2ntqKYo2zVfEda8FZjtOAqyztosVpTb/bkfsZ+pF3X3zDm2++p58moWlPE6vFEoOiq0SEYzz23F3fsH93w+HXX/HN3/5rvvq7v2e639G6mrPzDT/92c+4fPqEaBTZaFxTPQBkYvDEsmBDDIxeWm39NPO7r7/lN7/9LdoqYvK0i5az9QZnLESh+6yXK1brTnAalSMGj6sMfV8caAre19U11WJFKq0zUzmqquH67p7DcWQYI9tjz/3hyG6emeYgE8M5EGLCmErIhE0jdp3aYNuapumKu4wSqaS6oakqlJK0MxahvFwMBpXSVJXDFsC31iLrmpJIMPqifqmVwvyjX/z002WVuVg4Pnn5nPVqgbOOYZw49jMjLbsxE2KNz46kFabS1LUcuTHKBCZkQRyFWZBEwlnPNI1jtVoIOqqpQWlCSIzzzFyA0DlD3wvQxRS6tNBdhCXgfRDdWKWYY5BdGkWv9OUHP2KzXrLfbvHjxO3ttSC4YpFgKoWW5MczLz74gJvbO2YfWHZd4WAZuqqhqhu8gjnPAumLAaPgfLEi7o5cf/ea2+9f8+a77/j9b/6et198yze/+5zd22u++PXf8zf/xf+H3/7tL/nNv/wlv/rrf8nX//LvUN9eo+4Hagy1FlfFT/7op1w8fYxua1RT0a2XaKNZLjoyicnPCKAqM3lR494fjmwPR375m99yv9+hDSQi6/WKunLMwwghsWwXrFcrlkuxbtJas93dC8NBySbWWmg21jnqbvkwVVPWYl3F7f2BfgzMKTP6xNEHtseBmEHrSlRdMjjXUDftg+O5sgZX/NFO0qjOOVxhwIKYg8SiGZyyDIdUIUkKE0KGH6dC82HBFm8zvVot+OknH/OP/tEvCGEUoApQu4qmqlm2QlM+TXuSEnxuQGjBMctYMsRIKkQ3pZQgjLQhYcjWgS0gX1MxJUU/SbtkNwzsilJK07VUjZhsTLO4WMts/QcSoAhBL4ZI5RznmzU6C0f+t7/9DZxQU1FkO1VKGK3IIeGLMso4jQQ/o03BquZMCCLNFJhxrUM5yb27tuHZ5WN+/PIjPn7yAX/y0R/xp88+4d948gk/Xzzm4gjhi9fc/+1n3Px/f8Pul1+QPntD9+bAeuvZzJpNtmxULf3bquLi8pLNZsNyvcI2FSEnamdRJOZ5ZJ4nEb6ImcnPTCHSz57b+x23N3eEAv5eLZfEGDkeD7SdsFdTOYZL/52cE0M/MM0jzgk6TsbZVkA+YQZjyFrTT4G7ogBznCO7yXPwgTEEwSijRY7eFO0tY6S3asXVsHI11kq/VT5K1JV1o8kFJ4EuToeqmJ4p6SVLmVk+z5IyppOEKPJR//kf/xG/+ONPeHp5xuOLFSZ7DJ5lU9HUtegMGEsKEVUcARPvGZkRyFZjtSKnEwdJIHH2RGhEMyYYpkzCFHtPzxREc0Bm+hL+99sd/eFYUFfS8E6F2jwVHlYsv8BHH3+Mc467+ztevfqORdeKW4pCsKfRM88TtatAwccvP8IHAWSjDbc3t0QvlkTSzjsS40QmoE3GOMg50jQ1P/vZz/jjn/2xaHcBF8mwPAZemJZNn/nQLPhvv/iEv3r0IX9x/oJ/8vgl//j5j1m3HXXbslwv+egnP+Yv/8k/ZrFeyYSpsG1zEOeUeR6YpoEUA1lpMokhRJbrDf008f/6f/9n3O92Ml/RWmSJtBI2qRI3SGdtSYWicNsKm1gr/QB8N8awWi7p2pYYZ6IX5Zmm7ojBkHCga45j4P5wYIoZ4yr8FMhZZOJTEgZiXSSmqqqhbjqMFQo+RqJ1Tid3G6FwzylLAaUFB402GFuhdBHTdg5jHaaq0FZSQ0qcAtDPNytsHAjDLcsG2kYRwwDZc7ZZSTaY3gsnxEKG8zkyk5gLFC6ESIqJXBxMtNFoK+4z2jWoQqMYfGaYAzGr8uIq4WzlxN3dHf2x52yzKuAVKZ5yhpTkufe7PfM08fLlS9brNfd3N7z67luin3l8eYnVQriTU8LQNhXj0LPbbXn+4gV3d3eoop96dX3FMA2EKCZrx+ORsT+i0kxltRSKjcV2FTjDi08+5o/+8i+4ePaUxXLFarFk0YqKYFPVjP3AYbtje3vH8X7Hse+Jq4bNxy948Wd/xOUnH+IuN8TayowvBFTKVNpAFtPojIhZhDjhoxQ3X37/Pb/53efsjr0EpKIYKBtaoIKmKCfOXmSMUqF2Ky35YTyB238gZZSLWqUhY7NFZ0tOBk2F0Q1+zuwPI/0wMo7CHzsee2afUMUFUT5KO0wbLblrUTLUxhRmbqn4T7ydAtiXLrPoEEtUFcScfH/pFJwUQspDn9lEHQfqPJKnPYtWUdWKxARKtJROGE0JzxLhQs4CGiERH2jCCMVNa5SSsRzGobUjK1HE62fPGCLYiqbuQGmx74mJ29t75nlitZIW18OazdIxmOaZeZ6w1rHZbLi/v+Ptm1coYLNZs1i21LUVarJOQgdpGuZi2Y6Cu7t7VitxkLm+vubbb79FG8vhIMYbaTiC91RKACTOWbLTzNagli0XHz3n+Z//Med/9hM2f/Zj1j//iNXPP2L985ec/+kn8vXPXrL5+cdc/OlPuPzFJ6x+9hL78jHTWUNfQ2wdXpd8MiYqtKgDhrngGjLjNMlpEGa++Oobvvzm2+KaLSNYXQA+nPxoi6FejMXevSxaWySaTvfzhGLLWSQ6bZGFN1qjsoFoMKrG6gaSxU+Rvh9FRDpGDsNQYI1lQRqN0mIuV8DFcsSXizLuzZwWrfx5UifBDFmo8bRQH0bRCNG9qGCe/tNunliYTOcyKo00VWa5rNAWhvEojtLlGQSbKQBYpRDTDi1fGCu5ZrkfJIQbFKJIJfoQGOeZYZiIEapaZIxiyhhn8POMDzOucqJHe0otio/pCbnlqor1es12t+PN6zegFI8fXbJZr6FgX42R6NM2DXUtnYAPPvwR3337XYEkNtzd3XFzc8vnn33Bq2+/ZbvdkUKA2ZPHkTRNgnGwmmwN3mZufc9eJezzR/hPnjL+9Cnzz57hf/4c/8fPsX/+kvovfkz7l59Q/8XHuD99iX9xxuGs5rbO7BuNX9XMlSYaGdaYBLoAcEL0cqNzZppG7u7v+f7Va169ekU/DlR1g+K96JycPrJgx3GQ9M1VwvANEZA+6ObsrIjxVdgioJySBAED1AocFh01yit0NOhkWXULFt2CeRKafFXXEhULhiEkJBIi06rMe7pTPNGeSps0Zx6MB5JwxEuEPUXQ91E4n/jC6iEMyyODtkbR1FqmUp3FmIy14CpNVp6cpcmbciSpSFCglUVrh1FOdpexGFWcpJWoaeck/dJTPjV74ViNXmbHrhLj4RA8zll8mNHW0HQth8ORmOSoE10n2SgKXTSqau7u7lEoLs8v0EYXW3lxIKQIi9mqQhtpqzx7+oybm2syMIwju8OR3bHn5nDkr//ul4QcGbwnhkicY5EcEvcb1ziCUXhr8M6yU5G7TnG3UGyXlt3KcdhU3C4Mh03N8aJlt6nZLSxzVzHXjtFp6c2mRKAonBthmsYox/fDlTOzD7x6/ZqvvvqK6+ubcvS/ZxcYbQphW1TPh0HyUFdJ4ZVKYHGVY7mQFldVV6UYKtFZQhxKSYokG0BgjZlUpofrh4DVNCLJpJUWlZji/C0/r9iUhij41iC28ynJz0ilAHxYpAWNlorRSy7K7+IMLps2J0mPTrsko9CDgykHbG1p2hqlBInuaoOrNSbvsW5gF7bssgi/5VRhY0vDira6oK7PUThxHFEaowACRgW0SWhTHH0K2CJTNEVJJD9AmtFGsdwsiUqxn2e5l0neJGs0cfbUxnCx2TAfB1zMrJr24fuCF26+zzCnjKpb9mMA1/HTn/85PsEcM2OIZKs5+FkWkNF8e3/Pf/mrX/K275moiTTkbMCDnhNxmnBao+ua2WkmpdHZYrPDZotJkv9VtkHrCoXF6ArnOpzq0MHhQk1HR6tqOtNKs72qmK1i0EjFjGUYPff3B3b3B26u79neH+iPA2GK0io0mhgCXd1hc8WmPUN5x9TPEuWcJteakCSly0nm8MtlR13VMtb2Ca0dStdk3eJxzGiCiszZU3UVtjVgEh+8fM6zF09YdLVwtJzBdhX3xy1T9nhiUdfx5BxkZasMKeKnnuEoBnjRT0Q/kvxMDp4QJkKaCCrIZSK5ymQtCGAVZ1QMqCQF/Cnl0FEVD6iMMCsRukVVW7qm4vxsydlmia2MiAiXUE8sO6D43KfSmogFwxmSwIRDkQ/yUXwLwmnDlKQ/5YAPMyF4UkrMhRWaeK+Ol8rPaNqWyjiZm9c1ddXI7k3pAYeQsqJqGnb7I9o41mfnTDFydXXFcRypu5Y5RW63dwQU7aImacXvvv6af/WrX3F3FDRSP3uGcRKKRmlyGw3OVsIisA21kauxDbVpaXRDrRsaXVOXq6lamqpmUbXyfbZGK0OMwvSdk/yuMWbGeWa333Nze8vNzQ3BS6QKhR4SoxzzWkk6oNEY5Vh0C4Z+ZJo9i8WCqqmIKXE87EUC6iENSOXoLamd1mRrUVZs6/OpFZmTWNk7ced5+fFLmqph6iehJ/nw0ObM6X0XR8RGxF1ynibmycvHeZSJY+GkTbPoO5yczdFFg6GkmiXLRKuSMGTpSJAVulKKSmm0RlDfUQotqxVNZTnrVpxtNrS1g1iwqzGQUyAmLzKM4o8uIzBticqAtoSsmENinDzei4yN5JjFOzWLwNc8ynBAFvd7j6+UhWxXamfxuy36UsZYtFGl6hVZyRAClNw3psj5+bnkq7d3bHeiFfv02TPevn3LNM5QFFAWbYPWmq9ffc9vPv89b+5vOcwzg58Zpgk/e3KI2ASN1nSuYtl0LJoFXbOgqzsWTUdbt6J9Wne0VUdbdGubpqFuRbVPa0MmEaNnnKTnKqo0gu3dbrfc3d1wd7+VAukHWliUHrcpiCqlRaj54vISbQ0+eJq2oW06VJEummdffiYoJTqx2lhALO+NttTFi9ZoS+UKaMUYctIc+5HLi0suNudkH2hcJe0sJ6wLELp4SqK+nnImpCA97SQkgGEYxYYpyeYTQLqkDBnEDskYhDZpRbFMm0JV/wdFV201VVVjnAhJyBlbdq9WzONIbQxOa1Khgpz07lPMxBwIJKK2RO3A1pi6xTYdtm5RtiIrgzI1rmppaxnlOece8AJz0b46Ne/nsSiahCgCa2W+nHMiR2nVaC2odF9y4+ClUMsFRnh2tqFpWq6u3nF1fUUIkecvnjNNE9+/fiWo/gTzLMXE2WaDqyu+v73m67dv2R4PeCUSR+NYBMmmmexnlA+YbDBJY7PGYbAYTDZYNCaLRaXK0keW6JEFwBInKTCjnCrjMHI8HLi/37Lf7QQbW5i9qNO8SIEuFX4peGIWJUcUbNZrzjfnTONQjJaTiHtkxTTNTJMnJQo2VQSNrZVGv7GVQAFtjdIVrmmFJu8DPiTu7raMU+Dpoye0VY3JWgZJWrDT5FJIpZLTZgGaz4V8GZXQkqZpYpjGoqcg0yvJ3UW92xSzEG2kY6GRgltC7PuHtsVxWemq9EsblBG9LY1mt9viJy8ImhAkByq915giPmZ8TARlSNaBq1GuwdYL2sUG13TYIsHZLRbUtYhfGGPKESEdhBgEDJGicHymaS7ju/fmDyBvlnMSoWOWcasvtvCyXSWSbDYbpmnk1fev2O13KKP58Y8/4e9/+1vGcSIm8WfV1jBMo2gYVDVDTHz1+hWff/8dV7e3bI8HJj8xzxPeT8RpIEwjYZSjzw8z0zCLw/gwMfUTUz8zD6P8mZ+Y/VRODsHwTnP/3nBvnjj2B/b7Hf0w4EPAWEvTVIQgkkkxSY87nMToyjhbF/FmrQ3rzYq+H3j37h39MBTVc8c0B/phJEaZgFlXS2O+XEqL2bEqRbM2xbV9iuSsmabANMycrTcs2gUhJNqqQeVixFFqt5DApywsjmkSupH3zL6ken5mGmfmEOSE8VH8MHKGXGjo6iT+cfpaTgb5HvmoZXxmiaqCqsM0S0nGs6GqOp4++UDA3OPMvp9IaDA1gw8cZy+FjtIkU4Fr0E2H7Va4dkm3uWCxPKNpV1TVAudE8dAUa6K+P8rNL4vWVU4ghCkVW8zTMQiL5VKEjFMSIdySk/kQxD2mULabpmG9WVE3LW/fvmO737HolmwuLvj6u295c/VWZvVEnJN0Qy4YxoHb3Y5sDId+5PW7K3b7PcfhSMqSbwk2AbTOQCImT4yzMIfTTEwzqaRKKXliFCnReR6Z/cgcZAHLwh0Y/Sg5fAH3KC19VpDfL5cqOxcG8Cmvl9ciJMwYI+v1GXVdi9v33bYg1DTT6AlewCbTOGONo6kaQappS4ygTI2tJFCRtRi7Kc0cEsbV9GXCuN6cS7cnBlxTY+uaoEVHeM6JfpYF6YMs1DlKWpe0LLYYpUCTM0N+Txm9G6yp6NoFzlbSfvvBOqGkBVprEasbvCKbjmwWJNOQbUMyNdiKi0dPabozhjGwWJ2zuXxCtzqjW1/QnV/SXTyiO7vEdAuidURt0K6i6lYY12Bci6s6qmZBXS9ZLdesNxtiSvR9L8d5lNHi0A9cX9/SF8sgkAmX1gJjs8WuUhWT4nEcBd3uHHXTsFouubi4oKlbbm9v+errr7i9vuHRo0t88Hzz7TeEomWgrMIWu09QQvaLgRQyKUk/MSax/Tn2PTe3N+z7LXOYOA4HBt/jUyBpmf75FAgpEHLE51C+jrKoo8d7WbTjOOGDeMeOU1+ceoq2WGHmnnLWEljKGyY79+H3L4sixkg/DNRNzbPnz5lnz83tDf1xePDkmiYxyBOulszuJX8HlEVbhzIVSlmysqSoiEmVUxRClA1ddwuqrsU4x2KzoV4sUc4y58yUE1NOElELMAlVtBQQseWsiwGhESd054QGL++tQ0Cm5XfNmpzfL9jTQ09J0c+ZKVsmqofLY8RhRDe0q3PqxRnnj5+x2FyyuLhk/egZm8fPWD9+xvLyCdVijak6onZFjbsCXWFcg6s7mnZJu1iyWq1ZtJ0UG5MAXFIZux6OR7bbe1lQp5y5eGadFqsuu8570Ua11rIoC/Xy8pLlcsnbd+/4/LPP2G63/PiTnxBC4Ob2lu9fvWKYZubg0dagrMzzBeMtI8scM8lHQfiUOfzkZ+4PW+4OW/Zjz27cs+239H7PnEdmNTGlkTGPzHlkyiMzI3MehNoSA/M80fcD/XBgLryzaZoeTgdjyziz5Oen0+UfPrQVP4GYkoj+hiAdlijILRT0x577+60IsSmD94XFgUyaBMwto09lZHzubIUpspkRGSzIIECBMlTdguV6zXJzhmkamtWa9myFaVtiZZm1wuuiTMOp6i+do5RKX12hnMZaLZDDRrhepniLPXQDUhkcnP5/OlVyRjftim51BrbFZ8OcLT4bQjKErOkHj3E1z370ks3FE5bnjzh79IKzp8/YPHrK4vwR7eac1dkF7XqDaxqiMmKkkYX+oLVDF1JaVVmpiPcH0eSva1ISoHVO7w2LpcgSi58Yg/yyWj8UWqnInpOha2UiMw4jr1695vbmmvvtPRcXF3zyk0/Em/XmWqpyP5ORG5vyD2QpVflf1qiksOVoPpl6xJzY9Qdudrfs+iOHccdu3HIYdwz+gGck5BGfR0KamNOITzNTkDx2mkfmSboB4zQ+8JROb4rVJ2E6mb+rAgH8w0fGaiuKicaWjSAF5/F4JKbExfkFoNjt9sLSCBGlxQw5JrHTJJf5fZJ83xgxUdG2kqisDMbIaF0p2Uh126LqitX5hm6zplkvWF6cs7q8oDs/p96sqRYix6mK5gNk2YhaY5zB1Y6qrgUMtCy+Ea240Gglv+8pykrO+oeLFUDrusO0K3yyZNWCaUDXJNuAa5mweNWwefSCdnXOxeOnnJ0/YrO5YLO5YLVas1ws2WzO2Gw2tIs1xglva4qJUGQXTxOamBO7w47jcU9bVXS19FLnEEBbVos1XbdEGUPMMM9SrcYoOaQvbAOFIIW6xYL1ck1V19zfb/nyyy85HHtefvgRf/WP/4rf/PbX/Ku/+1fsDwesOSl1K+IcituMTFXUyatAAYitu4gll0mbUvTDwM32jn2/Z5h7jsOeQ79n8rOAS05XDtI9SUFSgSLeEZJ89GEWaou1D3QYzA9GrqUbkJGAc3okMlkjzoGVJanM6Cf2xz3jNKKAi8tLMplhnNjvhVZkjRaRvShdF6UlkuWcywb5Q6BKAWO8/3Nr8Vkxp0zTrVhvLliszllvLrh49JjHjx9zdn7BciUAdGPEbzYDrtiatk1L27bicbtYsFivWazKgq2lEDyNZiO6jHHF4DAXd5ukMub/8M/+N5+qksQb7UBZPBUzhjG13A5rbuaG21DhmzWrswuWjWOzrLlYLuhcQ60tVkk0nKNQgPtpwseM1Zqz1ZJ1XZPDyJQP3L17ze71K3787DH9fsv19g5dtwwztNUZJjmcsYzDhJ8DxoqFUEqZoRclwbZraZoGpy1vXr/h+uqa46Fn3/d8+PJDnr54xrt3b/n8y8+ZY6CfRuqmoXI12+1RHB1L+04pJQ5HOQGBujKs1wuWiw5rDEqIRmijSCoz+RGdAzpTZDUt1lRYLY4t6hQeSKX4EifB0zAllw2cT6iljOTPDwovgsM4HHu2hz2HYWQKHuMsrrV0m5bRzwzTkWkWz4C6qeiWLSlLf9PPUhd0XYMiYTWQs+ANqgq0JWtL0yzEdqjqiMrQh0A0mqgUuq5oly2uahhSRcwNWdcsunM2q0u6esOqWdNWSxwVVllinCTXxpBioqprFosly25B23ZiedQ06NqiKoepBP9gXS1tsSI9P+aMJ9FP90Ql2rdBZ3RSLagObTpCdoTkpGOgF2i3QFcdumowdYOra1wlLZe2rmjqiq5clVVYo0V4IYlQxRQ8/TzT9wPTKM5/u/09+8OuHPuGw6EnAd1qQ9uVm6cdOQtd2BgnjNcCqZP8ThaXD57hOBKD8NjrpuGP//iPef78OV988QV//9vfCh8qesHnWuE5FW6eDFjen8ryyIKimoMn5Eg+5bclD0ulU+D9TEwnAxBKq0kWvhxllL5wYb4WoLhM+ORHnqKQnECSNqeTtVFJVzInJW7p6Q7jQFU5mrZimAZyKcQOhz33dzfE6Dk722CsZX84cDjsSSmiil/sOA7yGrTmeBgY+1Hk/RW42lG3jfTJ60quqkIbK4grV2HrlqrtaJsl69Wa1fKMzfKM1epMTtulnJBV0+LqhqpuqauGqmmp64a6bqmblrpbUhc376qRtWWqBuNqshGvi6Ald667JdViievW6Ow6cAu0W4FuSaoti3VJ1chRW9fi/FJXBbHeVNSNCIzVTblcTWVlbKqRsS1Zxo/H/sgwTYQU2d9vGQ9HloslMWbutjuqZsnlo8eszjZYJ+JtEkU76raWNyyfdLKkpRViYJ7mB/eRqqp4+uwZjy4f8c033/D9d9+z3+8fJjm1q4Qw51yRRPrDdXp6qCLVOY5jkeaURXzKNzMZyihS+sYnI+jTAi2L8gc5WOb0HPL1Qz1VhgOndOmhJi7jZvlZpz+UpxiGQfL2rhMbqOKzsN/vubm+IYYgvmRdwzCO7Hd7pmmUfnf0hYQogKZ+EBG6cRIDjqqq5d+egDKlIwGKREQbWdRV11AvGparFcvNgsVmwWK9ZLlZsTnbsFquaBedmOq1rZjJ1ZVwyMrnTSteZQJmkoHSarVisVrK8y6lo7S5eM7m8gWby+ecPXqOzmZB1C1Jd+hqhXJLlO7QeoFxiwIZVCLWUS5KaqyUoBZVEfu1JwpEiYY5Z+Zp4jj29ONIiAk/iZFv2y449hP748jZ5WMePX9Ot1iRkaM35ywSRQUvoBRlHCu41hiEKXDqKFTOcTwe+fvf/oavvvoKZTRt20p0oUSP6hQxjCzEf/A4/VEI4b2fAVJVC8a39A61kcWbIXNauCck0g+X9vvFKgtaVp/Mr+Tnvb9OwOWyWNMfLlaK42AMgfu7LW3TsGi79/82CPxyHkWJfLFYUjnDOA3s99KZmCeZ2h2PR+Z5JqvMNElAGccJpRRdJ5PIpqqxVlisSvNQNNVdTdM1NG1dPq+pTp+3cvw3rUwyjRGmtKtlqnaK2qJ5Ju9F05bcdrng/Pycy8tHPH76hOfPX/DiRy958eFPefrhJzz78Kc8+9En6KgaoqqIVGjdoXRDpiGrBrITbEFOYteYiwJJiKVZHoThGURETBfxXEF6QvCBYR5FXmgemcMs4meFiXAYRsaQWJ1fstpcoJ3Dpyjg3gJIds7KllCCcxVul0Dy5uIc8+jRI1arNfv9jjdvxI5dNpR0FowVuyRrrXCSil4sZXG9f5TCsBhzpOIio7WMC40tSoilOFIF+niakf8grP5g5f6DRXv6ifIC5atSZP0wCksq8H5X5ULCU8D93T1WG1aLhXxv6WNrZQjeMx576qaiXTTEFOn7I9M84r2MwMdxYPaT6ATEyDgOHI572fiF81U1Eg1tkSpt2pauE/fGrmmoG0dViwF0VdQRT3BOjH1oiWVUSQMkHahKmmCriqppJL0oLc9usWK9PuPi4hGPnj7lyfMXPHr+IY+ff8zjZx/x5NnHaGUtqEqKrZRJyaAwpAjTJMZlElmVvDFhBhUe3qSYorAbQxRBWlfJgihHX9fI0VF3rUSpHLHFEebYT8xRsVifY6qKhKLuWnKWSdd2u5U3i4yfJ3nTjIXCQAhBeEvWOXZ70TTIhWtmrJDsmqZFKS2+CIX3XjeNVMQINFGO6aIxVVx1chlaSE4p0xljDNaJkBknUHIqTn1ZIvMJ8S8IJnleXTaO5OCncWNZt6d0oHDYQgzkYtnk55nZi+qitYZpntBKEcLMcDzinMMqGZEKp19DAu9ljNy2NcZqhrHHhxmlcxliTMQk6c7pd3v39h2/+rtfcn93B1l8E+pKpEadE3MPyFitsFoJx+8khYk4Smoy2miZRGpdTrPCjlAid5/K/ZahRUmCjPRl6xJp1+sNF+cXnF+cs1ydsV6fsT67YHV2hlY6F3cXMW046XFaBVYrlquOqhanlnnqGYa+NKsluuYsv7g4CIpowmq5EK2rR5c8evyYi8tLusUCY4VSbU0BsyhNxBCUBVOhqwpjRU5dlWnWCSvgg/Qcm7qiqmuA4nhdMw4Du/2eoZeCQis5Ok9N9ZyzkBx/yIVKAtUT4HCJaieaT5HhnAugWyG6BgpVgqEcxBIHlQx3k1CfJZqeImqJmOX5T60zOSolclkrAhISyYXqGkLgcDjy5vVr+n7AGJkQ5SLjQ5Q3XsSLy6v5QWpMysQk0yZ5bvlaG0Gxidp3RBlFWzcslyIQd39/z1//zd/wq1//GqM15+fnVM6xWq1onBOnl1EUY9q6EmnN4hdkKYYgVSXshqrGVQ22qguhUmw+kxLhPwGkK/RpcFHVdN2CtlvQLhe0XUfXLlmsOharjuWyE4IpRMge0kxOHp1FDdvkgNGipmetJoSZ47FnGI7MXugs8UGXVMzXrBac6tl6w9MnT3nx/AXPXjzn8ZPHLNcrSbqLJJC1Fm0qsrb4CMrVNIuF+MgqyVOnaWIYemIxdJtnj3OiKm1LNLTW0vc9/fHIOA4AaCO7WagiYu4rEV8iHZya5sWR8PQ+l9zRGEMKgXEYxEROFzs2LfR1LQj1h1w0JxlB/v97yI+VjSLRtChl/+CSnFrIa7Go3ewPe/phQGslkD9kk6VYrIROu+MHaYMul5wcAW00rtIyKyiBBQRtJ8Uk3N7dYYzmww8/5MOXL9lsNly9e8c//+f/nN/+7rfElNisN3z44jmPzs/oqoraGBauotGG2mhqI75slbUPwm+nNKCqG5l4naSMlAZlQBmUkpZW1bTUXYu2Dl1o4vK5oa4Mda2pK7l0mHvCdMTPR8J4xE9H4jwQfU/2AzF4hmGk72VBTNNImCf8NOG9GLg9HGtKU1cVm82ax48f8eTJYy4fXXJ2cc7m7Iz1eoVRClt2lrEV2taMXsSF66ahbkUDIRax4mEcH4SIUy7SNlrLwtYKP8vry1l6mFqVDFqJplR6GAxIrzknWVpSRJY3uyzolCQvVidhuiKRo5UR7Kk6+WvJJEqetBxxSQrQU/75w6gtKYfkwu8X7g8uLeNL72eBG/YiqCxRppMNKL09eZ7TJindiofHac8UjV+t5XjWugi1pXJaKBHHyyQpgKzj4uKcDz98yY8//pif//znPH7yhG++/ob/8r/4L3n13XfokLhcr1kvOkzO2IKjPuGpndZU/OD+qKIGrotZrfzkh0mINqaMo8XGyrqK6tT2qhqxpq9rmlrT1pqm0dS1Qs9Tzzj1jOORcT4wzfJxnqRvehx6+kFSgXkeiQU8MgWB9J38Y41RWKuoK8dysWCzXrNeFyp0J2okm9VGFp5SZG3EO8Bq5mlEA41zVNagbTE/ngXWl4qNZUpSIIQoai45J/qhx0ePrZykGkaOaq0kh1Javs9aAzmSgkfnVDhR79/nUxCOsRSXJ1MPZIwpi6WkBSWWyYKUhZlS6avm93mx/F3JV38QgE9L+uG/nEgPeIOj6NimRFU2ZQiCt5A8VdISskD0UkrF/bvk4jkDAsLXhf6NEllLSYtKF0ZJsZgRRfJ59pxt1pyfXbDoWj588YI/+fnPuby44Pr6it//7rf0+6NseB8giaawAZTKIp+vBI3lEQjqqX8tL+tEVJT7ZwtaTKkT9rVMGnUW6potqerDvyqm9zkm5jBymHuG5OnDTD9PDH5i8J59EIC2ShPaj+gUCcmQdEs0DqUiTs8o46lbzWpVs6wtrVKsrKMzDh2SAJqVhXrFdT8xWcXm6TlazRzefc9lpVjpzPFwzzj3aAJOZUwOkCbIwnaYfE9OMwnPMB+4P1yDiSzPOmwtelNayZGZY2TdLVEh8uxihY4TOY44pVDFJFgXAQdV1EtqozAq4yojfctxZPSBmCDGjMqKSjusqdDKlj+HFCGELGh9BOt7+piyTIDjqXd7MolW8vk8D6A883Tk6uoVSkUuHp3RVA6yRFSnBWDvUyYbxRgm9ocdSmXQmV2/I+WAttK9sDkSxqPw64qqYLaOkDNznIlxFKGRlJkijCFzvz2Qk+LJk+fUrqbRln/8Z3/O47MzjuOBb159zd32FtNaTK2JOpIthOQxlSZb0LXBVJqqdVRtjTYi/ud9QiRhJRVQ0ZG9wWTR1NJZQY5EFUjaE5nISjwgUtaQFCop9DB59seJ3WHg7jBwd5zYjp7DlDj6xO4wcne/J8yB2lpIckRqbUukUbIDnBKCmjMi3Vjp4nQoEzAFKKVZn1/Se89u6OmWLW1dMR33fPGb3/DZb/6e/e09TdEbLfDgcqSLU2OMRSitHLcxhRKBpfLIJ5ujYjWfYuJ8c45C2BNWq6KQYmhagba54gtgjXnQeNJaMc0Td7t7gQmeCjZkonWKzOXllU8kTOfTSyc/IJB++C3Sz5VYLV0FiUy3dzeQE3VTl0q6LPASrZG4TtOIukpWgguYZ48xmroR8Tcjc9iH9py09hyQUVbgfUplFInaGeax5/rdK4bjgUykqizr9YrFYsFiueTs/JzN2QbnLG/evOLrb75knEaM1aIqmYT9YIzFWs2ia1lvVqxWC9quxboTyu49Kzh68U1LIRRmbYnCKZNzJGdx9UlZlGPKIYK+PQy8ux94dXPki+/e8dWra759u+PV7YG39z3b3cRhP2N0w7JdUZkKZ4rSHBaVNDEW/OiJfSWrE6VPi1ijVCTlwKMnl6xWC3JKbFYbHp2fc399y29++Su++/Ir5v2RPEsFn04qJQj4JOVcCI3SOorlzTwdmaciKJWj0Vk5UtcXZyQUo/fELO25qqlx1pY8qpgUZ5F4DDEUpJIW0+VRSHSnlECO+x8e+zJ2PV2nv/vh5z/8+rTY0w9cyMdxZLs/UHcdlRPDZx8KQTMGYZNqMFaxXC1/UDsIxb1palbLlUjyJ/lZMSWm2RflbUuMklY4a8lZ2m2NS2S/p9/dcDzcEuaBw2GHDx7lDM1iwdmjS548fszF+QVd17Lf3fPZZ7/jeDiUgGSkezTPqJypnRPzufWK1bKja0Xh2xgZQCmVSQjw/pRWPmzOJLJV0gKT1EzWgahjmn/7f/A/+fR+e8/ddsvNzZbDGBmjZkqGKVnmVBOVpe5WVM2KtlvRdQu6qqY2FqcNxhS9LZUlP5U4hAKsyliV0ASGw5bkRTs2+pnVomV/e8v1m1eYGKiA1hgRjyUxFBO4nBNt26KNYRh70U8lM/RHpnEixYyrKuZ5IobSYFcyZVkulyyWC+YijDz7wDQWUYgsmyonaW9pIBfFw7puZIxrBARdV8KHMqUFlUll4qXRxuGM9G//4O/La5ffQTZESkKDVoUpIC44A9vtPYd+ZL3ZMPnA7njgOAz048zkZ0HlW41WmRcvngnGdZpLB8ezXi159PgRRhv8PJGCL1ErP4xDlVLFK0zwpwqotEKbTNM22Kqinyaylrzdxyhz/qqiqWUsf3F+TuUqtvdbxkkA9IuuK/m+CJ6gwCqFMwJaqpxIs6LlZ6rCMjjl03VlxZkSHnJZuWdSDwhpTIKD3vWe+z5wf8wcQk0fG4bcMOkFs27JpmK1vuDi/BFnqzXrxYJKaWzpvelTX7I0AhUis6lVLogmj84BlTzTsOftq+9pnWXc7Xj9zbfMxyONNuQQaIylcxU6lYq43PCMROzM+2hKFscbo41EotkXvIF0EKq6wlWOi8tLnHVkrbFVzTR76raWhWgE9+qcLo7X0m47RURj5ab2ff/ATZIjv5zP+XSdiid+UEj94M9KPiDRtTBM40n23jMOA1c392hjca5mfzjS9wNzmCXfTAllBbytjaFp2ge8KWXCJXN5SSWEDyenlCoWUqdN84dttMg8HcCPtJWGOHH99jX73R3DeGR/2HF7L4zj4+FICp7GVVxcXvDixTOG/sj3333LOA60bQ1ZHHcqJT3ytnYs21bsl2onTo1WoYzGOtkoqoCCxDhFujgpZnI6AYneA4hyTuioK2x7Rr16RL18TLV8jOseQbUmmQ5lhOZS160s2LZlUVsqLW+2Rcvqj4kcErmMa1UI2ByKhefE8e6K/vaGNIwM9ztMyty9fUf2M+uuozGOHCPTMKBKZTlNwn1CUUaqBu/nBxpJPDkaFh6RqyqqWtii0pwXfMEwjcQM+VQEJWESWCdKf84alm0FWebxQkGX/FNrWSSntpA+8fHLfw9t0NLakiNOhhQ55dL+km9RD0wCJUri88w0C+s3Zqiqhn4Qf7A5BPqhF22HQrdpu5bnz5+hlGK33WGMEebF5Lk4v6BpGkkfckKXF3YaUtS1pBnayKgh5yytwZyYppGcIkZr1uslx+Oeu2tBfqUoWr/Be+lk+JEcIqtuyfnmjJuba37963/NYbejcQ5X1oV4dEHtLE1d0bYNbVtAME6jjSpkUknR5HQsU8MijDJPRYmn6BfknNFV27FYnrFYP2J18ZTl+VPazWPa9SX16px6saTpWpqmommd9MOcorIZo7N4baUoE4+cMRkqFCYnVAw0WuOPe+7evOZ4e42/3xF2B9Q4o2aPDuJwXVkx1wUJ2ylF0UadJ4KP5GKReUq+/8AKp9BmpNUlf9a0Lc65khNlhmFmmMQ/DMrAICa6pmbRtigyoaQgACEFpsJyPS3EjBQNMUovWKJ0UfErYJ8QwoO6eC7R9CGHTRIlcs4C3ClsgZTFFM66ipBg8gEfg+SfztItGqraYpymbRvu7+9RRlPXNZB5/OQCbQzjOBJjKiAheU1N03J+fs48F1XDKLkxgDWOul5iXMPd/ZbvX73m7u6eZbPAaoXve6bDnjD2xCDjXl/YwykGLs/PWbYL7q7f8f133wDiFl5bcYI0ClROOGNwzgi+oWtolx2LRUdXQDRVkbWPUXQp5N54qVcKYP906bpuaLsly+UFm80T1pvHLFbn1IsNTbeiXrTypHVF5TSNVXROUzuwOkm1mRM6Z2wGmzM6RmxK2JB4+/XXfPGb33D1/XcMd3fkw4AeZ1zI1DlL49mItaUxGl0cqo21kFUR2PCEKLsNZIAgx2upvpWMUqVQUhhni8drJdEsBI5lCDH5AEogjEoZuralrizJSxGgdUFMFX19XRwWQ4yyWZLQTES0LEk7oKQtp8FGCPJac5G8TAVLK81+Oebmoncgzysy7DEpjscjV7fX7A9HGaa0NcvVUhaslYb8brujdjLtq6qa58+eo7VmHGXDnRwgq6oqGFVRa9Q/MI7OgNIW2yzolhdkarSucKbm9vqW8XDEZlDec9xumUYpPmP0MhI2muBnnj15wnq95vrdW67fvoEcqY2laWqayj4UWcZoYR/UFW1T0TSOpq6oC4wRZPoYY2T2IidwQuSFIrISQsD8u//0n33qbFEAqYTua10lrQ8tEwwRN1Cooo9sjRjZ6qLdqURnG0Imz4EcInEe+faLz/n8N7/m9u1rKiKtNjRZ3ADtSeSrTIgE0yCIfm0UIWWOxyNGi/7/YrUkpcgwDVRVRUxidJyDRF/npMDKWVEVfyilNSkmhnHk/jhyGI6EOZSxrryhzlrGYeBwOJBzLoWUwlrDerXh4vxMju6hp6rqkpeWSJlkYJCT5PE5SS6vUGIcfeKdleLrVAmHMDP0A8e+fyjCDoeB5XrDoT9wdXVNVpluIXQSjIC3K+cIkyd4z2K5wHvPerPi8eUjcV+PodC3paXYdR0XFxdMXrwi6lqAQiBTPqFSL6nbDa5Zsjl/zGp9jlKavj8y7A+EUdTKOVmpRrnflGmVqxwomKe5BIji01VAxzpL6pZkoZQ6R/Jp+VxK1FwminKvTlcukq9FLC9ndFVZnBMUknPS6rHGYlSZPliNsUpoPiqhlMgUkQLSyPKELLsgx0iOgXDcM97fs331hqUyPO4WtEpL1I0JmzIqRJQP5BhIUdD9kQxGKvZpLtGiqVl0C9qmJcYoPc3TIsmKylYPckCLxZJl0S+Q4kwipA9SweZSCCkt6Kimacg5czgcGaeRqio0ckAr0VV9+vQpP/nJTzg7f4R1FdPsGfqJfhDN1EPfczj27I89k5/wXkSDvY8M0w+OtGIALNTxzBxExkcrgzU1i/Was4szusWSpu1YrVasVkuxuIwRrUWnYLu9lzzQOqZxYrPeoJTCP7Bvxe8qI/5YdVOz3W5lAxvpn2ttiUkxzZmEIymDMkK7Dl58Bbq6ZbNes1ouWDQdRgu/LXrBWByPB+7v7piGnvP1GW3bcDweOe4PTOMIWcDlMr3SGCX9ekqdqsgYDUX/uFDcs7yxP6Bt5KL2WspczP/sn/6Hn6pcYGJWSaQrFuBGlcgn5bpU/kgUTCqSnSIQOE6C4LIKDm/f8rt/8dfc/P3vMHdbxrfvWGRF2PW8/vIbpu09L548whlFyp79YcucZolMNuPTzHEeRNMqeOqu4exsQ0qi1a+Q+XiKifE4oEpjfrM6o6oq+uNIzmCMAzS7/ZGb7R1zHOmHPZUzLJYLqZw1XN1cc3e3I2txk6Hw0Jw1rFcrLh49pm2XOFfzRz/7OT/68MdsLh9h3AJXL0BZcXCcZ3yKDPPEcZTFfBwm9vuB7WFg8BHlxLWlXaw5O3/Cj55/zKPzZ6SsaddLzh8/4pe//CVX19doo3j+/Bm7+x3TMHCxOWPY70lZUdcV2+09Z2drXr58ydXVOw77PWebDQDjNNE1C55/8CMO/ZGQkritJ3B1R1YVmYaqXuKaBcqKroPWRdTEe+qqZrU+o+1Wwv8ygil2rsLZispWeO+5u7tj0bQl8CS00YzjCCgqJ9EXgCjVv8rS8jIiVyzjXSUj3py8mCqT0ERxO1BaBlRFS8H8e//0n30qDWhKxfvQqyn7VD4Kc1H+1BmNThlCoErQZkW6O9BOns/+5r/m+refc/zuDVdffInf7lDBUxnNTz/6mDSPLNsO6yzT0PPm9Wti8lROwBA5Co37OIwkMpvNhq7rpF85jNR1jVJKJMzHGVJisVzSti0hZKZ5LlMdxe4gx+v2sGMKYvtpnaVuGsiKm+trrm92UBRjFIraOlTOBRXWsj47E0vPELi4eES36EAbzi4esTo7Z31xweWjSy6ePGa1WbM5P3u4zs7PODs75/zRJeePHrF5dMlqc0bdLei6BYtuiTaOyc8kI+YmX37xJSlHLi8uaNqa/nigaxreXb1DFYFipRUpJj548QIF3N7csOgWLJcL+uOBlBJPnjyj6Vq2+y22EsM/W9UinGGqBxUeW0uf1Trh2KVio2qshTLRtMUjQheNM1WGOM7KZPDtmzcoFI8fPyJrUVQnJbSVIjifomWWFEBzYl++X2oKASe976NI7iuzPXlkQEvIft+s/W88SoUbcyaozJxFNnxVt1xQYd7uCJ+94s1/9tf83f/j/8nX//l/Rf/lNzyrGjZa82ixQE0T7159z/3tFSYrdrf3TPue4/bA/u6e3dUdcZixCWzMmCBjRWsdbS1v0FysbyonizEEsWlXRtN1HboAnMXtBOYQ2O/3HI9HSQVSEpdrpQmzZxh69rsDldNUVhBeVVVJO1kJoDh40etKOWOtyI2KJ2Fi8DOehHKGatHRrVdsHl3+wbW+vGR5ccb64ozl2Yaqa8EZTO3AGqKGmSiM0Bh4+/oNx/4ojXYnR37TNAI2GmeUVrjKEkOgqkWJfLfbMY4j643YnA7DgLOO84vz0joT9cIQRfNBKSVyRU2Ls7WosFTFgFrJRFEVw4xU2nIn0PoDPam0mXwx7WuahrGkcIJ/SIzTyDSKaXIuHRPBEr+f/P3D6x8+Sqj8gwCqBTFfWAP5H16JnKVR71VmRqi3MUZiP3Hz+Td88Z//DW//5l+zuD1w96vf8NPlGf/mz/6EH51v+PmPP+Jis8SHCWs1766uuNnesx96juPI1dVNke6J5MJCmKYgoGVthGgH9P1ASgKFy2VkqwqutDoZlk1ilZTJ+OjZ7/cchh6MLtOWirZpsdowjyPH/YEUM21dywi3jBS1MWw2GzabNbOfoTBZF+sVGMPkveRUTpOtBmfKR00y/DcvnfFkxhwZo2cInjFFphyZVMIj6tQ+BG7v7ohBvMrmovRXVRX7/Z62a/j/lXZmTZIk13X+3D22jFxq72VmgAEBAqRAGgijqF8gmelJT9KLTCbTs36lZBQlGUFIIAgSGAwG6J7ea881dnfXw72RlV0DSjRTlnlXZnVlVmbEjet3OfecIhfa967r9tDJupYkNElSYUXsB6bT6d7QsUKZ6YN4qyzTEZVEWHmMTXBpSnROdV8PYkZriMbt0WoxxofMfZC8ZbfbcXx8TOoSVusNfuhxRNLEaj21EZFBL2THkrBqBeUb65ERK6Y5HCwb/MC4PvLR41JwclDPEp1hNptx++GSn/7Xv+KLv/7frF68wWy3/PgH3+fJ0Yxmu+TV6xfExDC4iE8Npkj5u5e/5mdffsFVtWWHZ+lbQpFhpwV2VuKThGVbc7vZkOW5bvNyUIxu22Ks2hhwsr33fU/VSonIGMGWbqqt1FAVh2KNsB4KOYYcjMlEBJHLYsLx8TGToqScTLg4v2CxWAgyH8BaFsfHpEUuiWFiic7iDaKm40XL6vFq/YC3hi4GOt/TBs8QI03f0Hgh1fBGACljqFNOS4pS+Gqts9LTN1bhhjKR0Q+DiP/VgnGYTCYYY/at7HI6JVrohw6XJFTVjohwhaV5QZoVRCMj9BgR1sAKecVISB2MldksJ3SaEcXgak266zrtmlk2m7WEVFGGTJ015ElG6ixRMQBECS+NJlbfMM6H0sBH6/Hv2MP/H/GLhyuOoYa6bD8MNHXFarXiyy+/3ANM8qMJrfPs6Pjb333B1/fX/M2X/8Cv3r/i6/sr/uZXv+Dr20veNis2LrBNIlfNll++fcW975g+OWMVB27bCrcomS4WRB0TDyGQajmmaRqyLKNtWybTEpemdFpw9spLut0JyVw2KWi6hrqWWS+nZROjTQbRNVXaIlVlLLJcx0ssi6MjtrutdK2ExWh8soKwtBJrVA5K+Qfkd2UK1sfxsYzmRCNEGSFG5VANuDQRo4iRaTnVuS/Vw/KBNJX5tFxbr2N3b8TsuiQhyzJ22x2LY8nYB9+zq2tW6xVYy6ScihZFkgtLoUmxLsVlKT6i2lnyd8WIhaI9IJ/BaOwqW7VgkwHyTC40meVKGIZeKhrRC1IMUXaPXhpMqLqh5E0fr99jr98wZCuiRboOwoNx+SgkxnhPHDw2GsrpFG9h9vSMKjf8ZvmBv3n5K35995a/e/+CezfwYnvD7+4ueXl7xYurS26aitPz57hyyuv7Oy53G7768Ja+SDj97BM2vuN2tyadzbj49BPpUkURnTPaHh28Z7PZsNlssDrP5YMoHAoyqeXu/p771b0ALYylHwbqVqjfs1TkRrtGSIV9P4g3SBWBZmTwbjyg8/mc69tbOt8zjNpkRkQ1AtoE0PZBjGPfXoHeilY7/G6NMmor8EPqsoOgznRywFipATsn1O0hxj1jeVBEmnUC/hm0AZBnufLX9qRJQpZLOLCrduyqSs6XD4DFB2h7Tz94fDC4JCNaJSU2ogpk01SoohAATDfIuE2iA4lpIjH2aCNRge/BB6xBw8iBoe8Yug4/SO3Y970a7Mfb/Lge9vKDNdavddnDmDUyfGOFKPxTxgesjzB4ri4vOXl2wb/+9/+Wf/kf/x3/5j//J/7Vf/i3LLPIF7fv+TDsuAobdkRWdc2ub8jTCcfHJxJSHC24ub/HZRk/+rM/4+LpM7bbmrpuODqW2XRjZdw6hKCFcEutBf66riknpcpPCogkEOmCZ7les93uBJuZJiRZKu3UYZD2p5Nuj8VQFiWzcs5iNqecTPayQWIAEicaI4h/H4RdWjAJsu2YEfOjWa6M0EjN0RqpLRojY+9WyzAW9SZBumn7jpoyNBojyd8hCCfNUtLE0XvRFkhcgkUK8jFKzbqqHqhHh8Gzq3ZUzY627wRfocmUD4G+GxiGSNShQWMTgmpnGZeQ5Bk2ScGKd+0HmWKWi1JqqwYxUllKRh284mwR5aEDGgDf98qyOOg82kcUObJ+z+33hAQPD4IXQoiPlo7mWh9JfMD6QGId6bQkPT8i+85Tzn70R9zh+er6PXVqaZ0jmxwxPTnG4JinRzxdXJD2ljIpmGYF2/sVnz15zmcXn+Drlm6zY5ZOOJ0t8Dshfeg6gcgJdyisV2t8EL6m+XxGXdc0bcuu2gmhhiZkIx7XJZK4ZVmG93LQU5cwL2fMpjMWsxllWVIUhaxsJHmQ8CMC88VCCNxGTxiF8M2gQwMYTJT6onRk9ETsA7+HEzKWCI06AYIIAzsjQBD5u6Lf8LBFSjiUJAlDL7Frnuc4q+GNMey2FW3bMp1NybKcutmxXC0BkT3qhoGsEMLiEAzeC8orSTPpYKl8ETitBjwQh4jwW6TVGT4/qikqFjmMGIkQRBorRmKUzzYirMSjCphcumUjAP9xDPvNFEp+fhgS6P2PymLjfX3CfoWIDTCZTompo2GgdZEvXn3FX/7kfzCYiHfg0pRvffYtLk7PKPMJF4sTnp2ckRrLv/jRn1OmBZ89/YQ//aMfkjnH+vYe33YczxYUScry9o6mbuSDGZmC9d6z3qyx1jKfzZiUJdWuYrer2G1rurYnasvROYEc+sFT7NuRAv52ScL8aMF0WioFrOJ2nZBF5EVGNFCUE4yRgx8PtjBxBObgSx6jXea95wxywfsgaueHHlX+X2fzscpcKBxW7CcbxrOhJMZOxnHSVOJVGYWR8ECQ+XIhp5mwAG63FS5JKSclTd0Ix4AOM0bFSKSJKid6bbki+mEy5SqxebCBaGQ03OtxiDoN4YMgqfyoO6ywSe8DPqqHRIYuvE6HCH2qlCgfr2/etPB/sGwUBSM1WCkaS6AtWWVQSvYuBJoIVYysm4q2bQR0Xe148/e/oF8tiXXF3BoWJjKPgc/PzriYTSiSQDl1zOYFhEBoe4wPTKcl19fXRAvnz58yO51zs75l1W2F1j1GYhRp8vv7e5pGGgdZnotBDwNd03N8dMKTiyeELlCkBblLyYzBIcres7KgKEqSJMMHKCYTdsp+EhjARlxqcKnFOBHmNc4QXQTr8YwyTIY0nWBMio8J0aREkwMZMaZEEkJM8NGphoKV+/o4aq0rkuFJGEzC4FJ6l9OTkhYL0eQN4P1AliZMpxMi4NIEbw3GoT8LZJOM2Vzk4wdjaIZAGyJJPqHatJjBMi+PSG2GMw5nBFCfpZYiszjjSaLXLpQXMjor5brgAt50QE2kIZhAFzxtHOiROL4Lnj4GBryquxs6kBUjHdAbaPpOFWU8vZfkeAg9mIB1Zj82PxqpOEoJm4SgQ+q35sHDakig98XNH5azxhVEqhMDfY9te3763/6K3/zs51y9fEXh4aKYcZZPeTo94jhN+dbZOX/87c/p1xua1ZK+7UjTjCcXF7x/9562aXj67BmL4wVV03Bzd0erzNzDINjO3W7Hzc0tRV5wfHyM95775T1t18l8mbEMvZS0RIFE+u6DllOKvODo+JhoRMeg7wcZJ9G6rnUiIJwpi0x6qOlqtQcexdvJoXX7Oa3Rg+wjgH/CMjzsagGkWJ9Iia4oJuoBxbuIFzWAI3rBro7bdtu2uFRA6iFGmSAO0h611uEHed9FnmONTKpaa0gTg1MWGO89RsEsSLStRiOfVSzg4P3Hx6V8WUFZF32A3kcRzPZe2IGi2pEmkSFGEdyOMlkir3nw9Xhn1y0/xojl8A08ikliEFnFoOWbGJG4y3sYBq5fv+by1Sv67ZbzyYw/fPYpWedpbu4pg2H97po//8E/45//0Q/5ix/8CT/49HOCH3j6/Anb3Y77+1uePX/O6ckpTdWwXq6otxXVtqJrWwaFE9Z1TV1X0ulJpYe92+0ASBKh/qmqel+7RAU7RsxskiZSq0SkkpqmYaJ42UFVWpJ0ZMBW3gAkoxI7lURJjtIYABze5CePwq3/y5JjLsde418DNnVMyskDfNIIAVzi5AIiRqpdhTVQ5BlNXeOs5ez09GB79ziXsDg6IkRBvGEgyZQ42cgxc4kDVWb3ctU8CGUAFgvRQUyx+5H2bxrTeEziKLqhUNBexfCCV4Mcw6IQZMBQx87F1sQgxwP0DWPl4b4Vi5a1N1S9EsYrQ0i9xCWbECmTFL+tePnFbwjrHVk38J2nn+B3NTQdhbG8+s1vmCUpN2/e8dtffkG9WuNC4MnFOZdXH7i5uea73/kDpmXJZrXm+vKKzWpN6tK9xGRUWaPdTrJ+7wObjci6W5VVdzphW9e1IH6UWVBu49UsGqhFUTBfzJWvaiAvhK4+am1TwBQS06IoI4kn/7HbI9P9pmX+3vVgrBLzYqSs1A0Dk9kUkyYElTVKUkmyMtV4bZuG6ANFlosGhBdegsVsJkD0KCMVp6fngsFoWtqmxSvpWz/IxEaaOoyRGik+YJTjVuCVjhgtJqrCd3REedMHRioXm1zMEht7r7HuiGVVD/u4mxWUSimMkwTj6/0eQ338cztS+kgLTDLA4A8eq1jYOMVoQ6Svdnx4/YrV5Qd2V1dsrq549+aVjKzoUJxxjnI+5de//Yrb1T3resuurfEM3N3fYqxksEPfc3N1TbOr8a0ntSknixOtX1oRMl6v5bExrFZr6rrGaYIiG5eh64T5WTARIzWQJSiDy+AH8qLg4uIJYGi7jkkxUYOUUEKMVg6TszK2nGZSMRivAbG5B6M7XPus+f+xJKNWJzG+ljN0YSCfFBSTCUZJ1JI9B5d0lYK2RtMkwSD8Y3XdMJ1Mmc3mEGTuLc8EH+yc6JDtdjshhetqohGuV2OjTqV6HfT7eEWNdaQCJTYgCajcJ4rXHD+/V2MdVHdNvj94U/GoWt/Xuq3f295hYvtxoru30RiwD7U0KQDzyMrHQbChFVFbGyL1asvt23f02w20LUNVM5vO+PTTTzHW0oaBdDrh3f0N04tjzr/9CeXFKfNn59RNzcuvX7DerFRUrZKJ0c2WxKb4zvPiq5fECCcnp8pPKoYbtaD/AGhBJ0qly+JDEFVHJyPaIHNhm/WGNE1pmobptGQ6nQofV1Uxn88ZhoHrm1u5qqNoJwgYXE5I4hKMM/tmRozihfeZso4iPzbgf2xFBYKEEAiDsHgPUbzVEAKTaSlJnjpu773S9giXqjg2y3RSMnQ9fSvAGKeEcV3XE/R9T4oJBujaBpCyXNNWVNWarquIoYeoBkygV2UbaySiNRpCjJWLoCNCUXeloOGUc46tskeOGFgJoyQORys4AH0vWmxC1yoe2BihfZKoRb6snsOo3tt7rzGsrv390d2HCB6shxRLZhy+bdku77n98J6hrjgqC4rEMSsKTIxs1iswUHUNq3pHzBPa1FAlgTaB+82SYpJzcXFBWU7wvZDwVttKqHAGmBZiVHVdUde1oIa0xoqRemzbdVKftI6mbZkvFvRa7C+n5Z6fKwQJKzabLfP5nKuraz755DnGGK6ur0ic2xvt+/fvMNZwenpKiGEPIoljkKn/yrGVg3t4vP6pX/uTOG6nBIYYSIock8oFmheFJCohkCQJRZZTTgrp1HUtQy+f1VlL37V0TSsMMYkkZ2kiXFVpJqM0bhyejAN+6Gjamrqp8L4hhBZ8S/Qd3gspINFjEIISEx9ap+Ihg+hZdB3T6ZRhGNhut0yKYm+camkH36Ner+ql4+FOo45yH2h8fKwOb/aw7TWuMUQgRkwIhHbAhsgsnxC6nhdffclmtSIOA5ZA7izb21uuX71mqGvOFgt839K2NSYx1KFjOzRs2h2b3YbzszM++fQZLnFs1lu26w3VZke1q8BHZtMZzlqqSiZIoxJOFJMC7wP3y6V0u6YlSZrStS2TspSQwDmm05ngOdEwRqdLRyhe07Q8ffqUGGGz3eJ0+mCz3fL+3Ttubm6YTWekioiSZOThRIwHfkyOxoTin7rEQ0r3yxjBgQ7ey9RvlpHmKdPpFB9Ek3XsgqWpdrzajqZqBNFvLG3TUu8q0DauH6TJkWUyrZqoxtkoQRTw9ENL19X4vmboK/qhou9rhr7G963K1ouOC2h4qMQXMq8mxhQU8C3JniZn4cDwgtqVhhNyDA7Cz7GWq7vU4zU6U2nTaqdrv1Xt72tdNkacl3EWBk9b1bx6+ZI3L7/Ga5ttt9uRu4TJABf5jB9/74/50+9+n6dHJzhNCAQq1wkJhrMcnRyR5znL5ZK3b9+yXC4ZBp1HUnKwpm0JYdAulRAFl5OSphGxtrquAVFFcYmMkcxnM0kokoQsybRjJFvT4Afu7+/3Nd3FYsHz588F6aUaCUeLBXlecHl5xe3dHavVWgxetzJrhbVQvM3/p4fVOJt9Hz9iE0da5EwmJUU5IdGGiTGWiLRv8zzHuYS6ku6WhBZS0hr6AWesXJyrFTFIDdsmOlVshXlFDEY8bT80Hy3va/Gy0esMnxjsA9+utOul8ZCy3W7xXohH4r489sgzfiPUlGRT3od8jxz+/8GuP76A3hWk7oHRji9s4sMLGgy+7/nw9jU//+lP6LuartEgfugkgQqRT08v+INPvoULkV7jqLbr6bseM4BvRE82S8QrXn245PLde5qqwkQo0gxnjIIlPFGqUspAnTIod+pkMqFtazZr8Y55ntE0DfP5XPvrUpBOncMllq5t2S43THKZ4SqKgu12y+nZGfP5nLYTLG1ZTplMCuaLGavVihg81glO94FHTOuTB7KUe1Pce4MD43x0bNH/NyPWAPlukRZokmRkE5EaSrNcCX+d/q6U9bIslcHIVljJjRHa0a7vQRllVqsV3SAQQPZqhOLJBpWAH0KPH3VxvTA7Cn5D5vYMykRnZHxdeAPkpAiQR/EEQdhePjLTyBhA6THZ+0IiujuhF48mdI+P04ORy3MgYvd98IgUkNVYTZSWYp/l9IkjusjQbPDVHTPb0a2vMMOOrLCsqxVvPrzhzbvX3K/ueH93zZfXr7nxDU1iBFyxbak/LNktd8QhMlQdq8sbFnnOxeKI3EKRW7phR+9FICLLCxmoiIbJpGC73VBMcspywuAHhiA06CF6CT9spG2EG8oRyVNHEiO5s4SqZvnhmjRKYyEiCVtRlsQooQMm0nQbFosp5+dnNHVHDAnGZEqln5A4oZ4feU+jMdIhxEhPXtFbsnTu6GAZY2TywYoR2miEyyE4suiIXcCRMZ+fEIzDG0N0hognyXTk1BiyImfwA03bicFYQ1VVNF1LkggHgCSnhtRlxGiJKgcgBiX5gFGYocFhghGWyT7SN+JoQtRk0MtoOoBNHJ33NF2n3TEjwH5kdBzcnu1RIRNy30f8EBh6zS3alrqp6VrhGX7sXeW8SBwtx8s+gF+IGl9pP5wgYJjddkOWOFJriF3D2WxKtbyDoSNzjhi8qPAlCbOjOSSWbVVRZlOSLBVJnRBJMZzNj1jdLYkxSG1w8CxmM1JnmZcl89mUsixJU5V7TBJ8kPEUawVuRxTvFGNgt9vgB2GT7oeO+7s7jhZzpZVPmZYlhkiWJjw9f4IFri4vCaqNELxgUYvJRLZXLXGFGElTkdGMSnKBZushBEKU0Rz5/bFWLWwvHCYd2gH7xu3weOt2V6Q5RZbpSYrCXp3lcjEE0Q4YwxE0aZMlIzyyBFyNZvZd19K2DdbKBSLhkd2HMsYIbZC1AmdMkpTUCb7ZqGccS1AiNTq+f/nWD72CZpTVZuyCgrT/VG0xRLk+xnJYjGJb8roSx4YxLHj8dbhjjZ2ucT1OvoiepO+wTcPd2zd89ctfslutOC7nfPvZZ1wcn1G4jEU5o/Oey/tbInB8fMwnz58xK6aErqfe7Li9vmG7XjMpJ+RZznqzpqprQoTVak00Ms/ufWC3q2Tm3SWC8UwFbkc0+5ktYwzrlZSrZrMZRMO79++p64aTkzOskfGZ6XQOUdRRynK615rtOmn/Etk3EMLICIghyySWFKGOcY5soO8HQowYrNjmvmIgBiBnT2B4Rvb9b3jZMZEcz3yMEAgyZp9mmswZprOZBCBRJZ+sZPr7kpEa7d4jgVD+KCFb30vZECMXvXPyvPH4oUmTvBeJ0a2zEvsroYjXodCoWFcTxVlEhL1GklIpQR2Oco+mOzqXKJkYUY/zWKYaQejeSyInh/LBw44X17g+mjgYqwNREUYWmFrL8t1bXn3xaz68eEERIs9Pz5llBROXcjY74pMnz/A28u7qA5vdDmsteZZTbbdkTqgXn5yec3p8wqeffkqMcHl5SVNXNE3DttoRlQwjBM92t9VSjCDYE9UzsKrwHbTU0/WispimYlwxwNdfv6LvB6nHJhlnZ+e4xLFc3pOqBKi0ekVsrdGR5NlsSqe9eR+FUKOcSjE+y4Snvx9EuSYG2fD1PB8Yj8alWj/cO9xHa/QYAfGOUdmqQfQM0iSHaERzV3m8rFXNrP3fGunnpZUqxhCo60YuRtUxaNsa72Wgc0xC5U04jHF7WKpBjH/0tlYsDT/INIcBnBHOBj+IoYUgRnjgV/fHZLyJXclu4kfIYXjw3A8eXHAfj9foDFBPa0frH2tjUk6QFzIhkPYNq3dvqG+uOcoyvv/tb3MyLVle3bC5X2IDdE3HdL6gmM24X6148fIlm9WK0PVMskxiRh9Y3t/Tdz0fPnzg+vqaSVmyWCxIk5RiMmE2n1MUhWxhigkVrqjRs0jyEIJwv3ofePPmHXXdMJmUnJ1dcH+/4s2bt8znC7I0pyzn5FnBZrMV1b+mFayokQNZq+LhTJMv61KNvQJZUVBOZ9JV0+Rv0It5GPvgEuKpp9Pk4NFZkyE+vS+mrt1DrUMaSBMBXsc91ZCosYAcA6GnlBcyaCw7XhRWvH2Ikuy2ytllnajp9H0vGFc11hgE3EKU1xm9toDDBSAz7gSDGtPYuo0xSHKmo9yjMY1b/GhkDx5SjDPoaMxoX6OxDgejPvJ/j9ZBxyuGgB0zRx+EuW+sqQG0dc3161dcfv07fLXlZFLw/uVL3n/9ijLLCL3n+sM103LOk6dPpdviLM+fPmO1vMMZS/SBru0IMWIVRX99c626CQ2v3rzeI6RkGlN6/tbKFpwkwmfqg3R7xqrAEDzb7Y7NZkvfD6Sp8LOenJzw4cMly5VgZ62TUZejoyNhJtnuWN4vaepGEVkHI+R5TlChYh8gzSRUGHSN6tboUODoUUePQRRPEoJqJAyjZtfHC+2SBe08iQnKVixxHxgjRG5JmgmnQJKSJpmWuMTIgpcac5II9iCoPlnfi75XjAFjoalr+k4SpiQR6nkwBKW0HJ+XJoJe00sCQA0vCJY2BMIQCL0nDMJ2mKozIUotZfSgsmtIjNr3MnCZZfmeDzdq9YkoxwKQ0OMgLDBaq5b3Ie/H7mOEMRgekUJAXe34+qtfc/3mFaUznM6m1Js1u9WaSV7Q1g3VtoYA15dXdHXLJMt5fnHBdz75nEmaU1c1V1eX3CzviAaKSUHd1BiVSHJGRDN88PSKRhfombiuLBNSYeH/kpOaZTm7nWimOufY7SpCiKpROidNc96/e09eTIhRDG82n0sJqxW+1aqqAOVLVRogp15MPr6Rqp9uePZgMG+fDATZpuSIjif396yDKaWogBw5UWNwML7KeHJkyx8J0Y4WRxRFgUtkDF12a9mLD8ktxjcSYhQBQMQQA1Kn3b++/o3x/Y/ne9wdJEbVv6HvlSj8WY1OJzurZUPl8hJDEo97+Joh6EUbAlW1E2ER5d0Ve5VELIznXP/Y42M4/szKtnbQVVBaSyKsV0uu3r7huCyYFSnNbo2NgSJPubr8QNO2nJ2fc3d/z+nxMd/7znc5OzphUc74wff+kNl0SgiB9W5H7wemx0dstltWaxkLPj074+L8gqgZ+KDKNHJfyhl5Mc5apWCEYyBJEuqqBgxJkrHZiFbqbDqnKCbSJfKRzWqDHyJ5LhjTzUbKYkkioyBGO2POJcQgXSJJG6yWq8SIjBFWRQHcWJ3ff3xA5eA//pIKwoOx7n9GPLSFgyhQv0fYrDbEAPPFEUU+IdGZL6tiIg/J1z5akFeIAgD3YSDRyYR6JJ5TD/7wJFmjBwPdJUY1ncNtXEEtMYpKT2JFBnW8DMZ4WIz24XsM0nioqgpjZZhxfO9xBM0ozcBjQ4160Yz3bVDc6BhnjOgdHz3bzYbMGc5OF2zWS968fkWeZ3z++edY5zg9PeVHP/6x6GslGZMsZ2g6NqsNu+2Otu/xRPrgMXnKZD7jw9U1vfdMCsF9WuV2HQaRfBcv64W+RxMxa0ctK4EESkxmheY8SRiGgbu7pYhT2HRfxrm6vsFax2wuosudkkw455hMSkCEOJwSFrtExpyjUQ80TmEZqS+OZMZBT6jEVfszvU8uxjUa9RgKxKhlHS3vjPHZw4mRE26ixK03t3dMpzNhlVSYYdCEM8+FoXE0qtHgjFFMMNLvj0SctUQlUR50ytUoczfjrJkaxt5ARw2JEV01DDhrydOU1CXyu/skXfIKqaU+tPflApHf63Rcv+863erF0MWYxUHJDOFDvPqQWx3EsFF72zFKoXs/LqN97Nlsynq15MPle5q62qsQnh6fYpAx6jzP+eK3X/KzX/wtr9+85ur9e7765Rds7+7ptzv6thVxuqai7xomqWiYXl1dcXl1pScvEoYxeA/4XoJxKcVYog7POZcQfCDPCspsIrwIxrBer9hut7hUWAdHivdh6CEE5tMpnzx/BlGVBNH0Vi+GECWxMVq6QfyOej9BGllrkctrNJIDvxkP/ap8jZ5hNIaxq/jot5ANmP12iIXBS8v46PhYMvckJVeqeGv1QlMJ0qBhlEFHzZ3Urf0wEAaR7Eyc0+xe/5oR+GI0lqBx8cOYpBqjAuDlnAwkiWAuklQYEoNCBKM/rCmP9nSw86gXTTS+JsjxjBoS+OjxYdgrxRNV43dM6oJ4a6IQEmKCxZASTEpvE2yaE32k3zbc3S+5W264uHjKfHHEYnFM9JHJZMJus+Wv//v/JCsmfOuHf0yXp8zPzpjnU75/9ozPbcmnIeMvPv8+n15c0PethBRZih86Nts1u7bC5SnlbE4/eLqmw/eCXRi6jsSle++QpTlDF0hMhq88oQkMVYcZoNk1tG2PsRJrzhcL8mLC0A0MTU+13tLvalyIWB/IXIozlnpX47X1mzpHahJSk0AIolxjAtGBkWgA6yJZokLEWvphPDHqPcfHBgNBRsqTA6mjMZFAvTcmYk1HjDXYHh9a3rx7zeJ4zsnpiXBxOafMLB6nlOsmBlJrSYyBGEhSh3EQjSc14EIg9B2h65DIWyaKo4VgA12MNCHD2xJvM9oQ6bzsrvfLW8nguyj45tQSkiizXihfhfL5ynCi7h5jQ0IrCmO9O02lLFmWU6wzBN/jo6djoDeDtInbDtP3mOjpQ09wEL1ByMcicYijh40yzqtXV4xSgx000/z2559zv1xTNy1v3rzlf/38ZyzvV2S5eErvA23fE53lZrPkrtpQTKecX1wwmUw4ns84XszxfU8cBkwI+EY+SJlknB+dYJHW4hAjWVHgoxjM/ko1gvecFiX1ZseinOG7nqvLq71UfLWrPuroOCSxIETmxVSYEZsOQiTPMkHrI2Mo1kocN/pQxFFIrTSMY+/i9SWZGeui0nsJ4dDbikeI4/jLgVGLJYtXR0+sHRNPLaTf3t7QNjUXF+dMFzNhW8QwhAHjpPw0Du85KxdAomrbkUiWZbrNi3eTv4l4Lg0fZGM1WJdhXIpxiTxW7HEI4lXv7u6w1pFNckIM1K1MM1unXnm/gcjrxj1fgVR8YoyKFpOuoPeevpfwQMis9UVC4OsXv2Vze80sz0lNxIxaXcKnQ3yow44PJdCGgI0i8df3A8+fP+PJxQX9MHB9d0PVNRTTktnRES7LqJuGmw9X7KodX96+4su717za3vGu3fBuc8f1ZsnyfsmbV18TugE3RGzvmWA4yaZMTQKd1AtjYiFP6LyOWET90E7EJLqmIXOO3Doyl/L0yQXr1ZrdVmUlg4hB7KctfRCDnc20dit8WYm2XZ0KVljnZGs+QFCJxUpsNoSAH8ZpjEhiRX9WDHTs5OjFf2C0j2+HydHhLRAx1lJVFZvNhpPTM6azmchbWgm9+n4QlhotAwquQRosaSqS79aq9oFx4oC0MxijsL6MRoV2p7JM2LKtlR3A+8DQ95RlyXq13ueAQ9/LBW0k3LDj6JDs6+OLEvyIlZUBR1DEmFVyOFX8iYMStAAmRhLgw5s3/OKnP6O5v2eK4D963zEgapzehgd44Yg3jDFgQgA/kFrDannP7373Ah8GqqYiSRI+e/4ZWZELd9N2zWa7YV7OOJ4fE42hd4737YarrmIoM1yRi8ENAeM9zkemNuM8mXJezkk92EG8Os4KmMIPVG3NMAxiGGo4iXXc397z1W9f8PT8nGdPnuKHgemkZD6dyWcJMgnqosFFI9oL1jHNC8pigtXWrHNSWiuKiZR/osa0KA+Weg8fZPbJ+4EwPHRq9gnHPqlSGz002vFM6i1GTU40YYtalZFmhKdqasrZjCfPnmFdokziMu/lvSdJhX07SURGyCWaqStjTJ7nakyy9/sgo/sYpdCM8liUW0Wk+jBj74denh8ju7qinJSEEGkbEfUYO2YPXnVc8liaAdpsMMJhNh4DOSYaOgwDBJkRND6QAIu85Hf/8Ct+8l/+kquvXuIagTn2wTMg41o2BBnhllBcvSsBEz2ZE9KKV1+/4t3bd5wcHfMnP/wTjo6P2Kw3fLi7ZNPv8Koe44yhj7D2HS9uL7mq18RCuFCJkdwkpNGQxMg8LXhydMrpbM58UmpcqHhYK/LxTd1IcfygJtnUNdWuoveeD+/e8+GdvK8/+PxzZmVJZhNi77E+iqfFKPlCkHHvuXTWhq4ncQlZlpLm4gHE0IyK42mINBqgj2KsyiQ9eAEgPxjguEtpCLPftb55CyNzysGKQFU3xGg4OzvHupQsy0WG3ckQoFeeWqfcW+LpZPYNEBxwKrwG8YBjYqx4BC1pSXIlhBkST0uS5fVCwhiWy5U2JMQtp2mKidKskF1m9Nbqwfc7u1QWomJmEx0eDVoqReEVwQfwDzRPoRs4mc54enTE/Zt3vP3VF5hdjSXgo2DBvAnYEKPoQPlesuWhw+C5u7pkdXfDD777PeaTEobAvJxycX7B8n7Jy7df0/kW5xxPnzwldY4szzlfnBKdZX56jM0zblZLLm+uubu7J/QDk5hwOllwfnLKZ599xtHJKVlREGKU+aMgwh6ZE2T9brMl9F40F0CmEgycTKfc3t/RNC1np6ecHp/gjKWtKvqmxURIjcN68bSJS+hbIYA7mi+YzmZY7SbtSyaqDyAsKzLMN8aoYmmaVB20IdEefGR0rwe3A2+6N8yDcpC0KAUU3bQdGMNsviBJc4yBNM8x1qqHlM5UmqZ7TIGU46TjlqQp3gt+V+JLgzFSYxa2QlFs9AHJIBGvOxrZoKi3GKHa7aiqnda8dUph35KWBk8/9HvjFcigl7XnQ5PnjcdFLgjFYUQwCC4kaofQDz02eDLgOM/Zvr9i+fYdSQzEvsMo/5uNWtj2wdN2LdZG1st7Xnz1Jddv37K8uqHMcoo0Y32/4lc//wW31zfYCEfZgqmbsFmvxGu1HRen53z25LkwxvQ9Q9uLXM4w4DBMXcrF8QnWWN5efuCrN1/zu3ev+XB9zbs3b7h/fwVVxzQrmOYFm/sVfdvidEwkWsMQPCZLmM5mohdrH8TtnLHMJlNmRUmZZuRJSmosuSqbLO/u2G033FxdY4wAohOXSEWASJJlApxORN7S2oQ8n4BiJobOQzDicYOkqR8b6Wirug2OW+beCz38fPRqY6PE2YQ8L0iyVDS7fGAY5P+jtm6NFRZsIvtsfAT1ZHlOlmm8GC02SUmSXMiLkxxjE4zWqcdxbsEhPIQEg0qceqUfHSsacpFpM2usNcd4CCfYe2PnlKPLysSEGO3hsdDnKgAoSiSGA+wQWGQZRYz8/U9+QrtcMXEO03cYP/B/AIeowBzn+ziaAAAAAElFTkSuQmCC" alt="Dana — Hiring Manager" style="width:100%;height:100%;object-fit:cover;border-radius:inherit"><p id="avatar-fallback">Connecting live avatar…</p></div>
<script src="/vendor/napster-companion-api/2.0.0/bundle.js"></script>
<script>
(function () {
  var AGENT = __AGENT_JSON__;
  var AGENT_ID = __AGENT_ID_JSON__;
  var DEMO_PROVISIONED = __DEMO_JSON__;
  var SDK_GLOBAL = "napsterCompanionApiSDK";
  var stage = document.getElementById("avatar-stage");
  var fallback = document.getElementById("avatar-fallback");
  var avatar = null;
  var sessionId = null;
  var connecting = false;
  var pendingSpeech = [];
  var activeTalkId = null;
  // Stagger demo iframe SDK init: alex=0 ms, dana=4000 ms. Prevents concurrent
  // getToken() calls that trigger Napster vendor_rate_limited / cooldown errors.
  var STARTUP_DELAY_MS = AGENT === "dana" ? 4000 : 0;
  var personaPortraits = document.querySelectorAll(".persona-portrait");
  Array.prototype.forEach.call(personaPortraits, function (img) {
    if (img.getAttribute("data-persona") !== AGENT) { img.hidden = true; }
  });

  function showFallback(text) {
    fallback.textContent = text;
    fallback.hidden = false;
  }

  function hideFallback() {
    fallback.hidden = true;
    Array.prototype.forEach.call(personaPortraits, function (img) { img.hidden = true; });
  }

  function reportReady() {
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "ready", agent: AGENT }, window.location.origin);
    }
  }

  function sendNow(text) {
    if (!avatar || typeof avatar.sendCommand !== "function" || !text) return;
    try {
      avatar.sendCommand({
        type: "send_message",
        data: {
          role: "system",
          text: text,
          trigger_response: false,
          delay: false,
        },
      });
    } catch (e) { /* speech must never break the demo */ }
  }

  function speak(text) {
    if (!text) return;
    // The demo may start before the SDK session is live; hold lines until it is.
    if (!avatar || typeof avatar.sendCommand !== "function") {
      pendingSpeech.push(text);
      return;
    }
    sendNow(text);
  }

  function flushSpeech() {
    const queued = pendingSpeech.splice(0);
    queued.forEach(sendNow);
  }

  function handleSdkData(evt) {
    if (!evt || evt.event !== "talk_state_changed") return;
    var data = evt.data || {};
    var talkId = data.talk_id;
    var state = data.state;
    if (typeof talkId !== "string" || typeof state !== "string") return;
    if (talkId !== activeTalkId) return;
    if (["preparing", "started", "in_progress", "ended", "canceled"].indexOf(state) === -1) return;
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({
        type: "talk_state_changed",
        agent: AGENT,
        talk_id: talkId,
        state: state,
      }, window.location.origin);
    }
    if (state === "ended" || state === "canceled") { activeTalkId = null; }
  }

  function handleSdkError(err) {
    showFallback("Live avatar unavailable. Stand-in avatar only.");
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "talk_error", agent: AGENT }, window.location.origin);
    }
  }

  function disconnectAvatar() {
    pendingSpeech.splice(0);
    var current = avatar;
    function post(payload) {
      if (window.parent && window.parent !== window) {
        window.parent.postMessage(payload, window.location.origin);
      }
    }
    function succeed() {
      if (avatar === current) avatar = null;
      post({ type: "avatar-disconnected", agent: AGENT });
    }
    function fail() {
      // Bounded, content-free failure event; the parent timeout blocks cleanup.
      post({ type: "avatar-disconnect-failed", agent: AGENT });
    }
    if (!current) { succeed(); return; }
    var result = null;
    try {
      if (typeof current.destroy === "function") {
        result = current.destroy();
      } else if (typeof current.disconnect === "function") {
        result = current.disconnect();
      } else {
        fail();
        return;
      }
    } catch (e) {
      fail();
      return;
    }
    if (result && typeof result.then === "function") {
      result.then(succeed, fail);
    } else {
      succeed();
    }
  }

  async function postJson(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
      credentials: "same-origin",
    });
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) throw new Error((data && data.error) || ("HTTP " + res.status));
    return data;
  }

  async function getAvatarToken() {
    if (!sessionId) throw new Error("no rehearsal session");
    const base = "/api/rehearsal/sessions/" + encodeURIComponent(sessionId);
    // The demo is an explicit opt-in: grant the same scopes the main page grants.
    await postJson(base + "/consent", { schema: "sah.consent.v1", scope: "rehearsal", granted: true });
    await postJson(base + "/consent", { schema: "sah.consent.v1", scope: "avatar", granted: true });
    const conn = await postJson(base + "/napster-session", {
      channel_type: "webrtc",
      avatar: AGENT,
      purpose: DEMO_PROVISIONED ? "demo" : "practice",
    });
    if (!conn || !conn.token) throw new Error("no avatar token");
    return conn.token;
  }

  async function connect() {
    if (connecting || avatar || !sessionId) return;
    connecting = true;
    try {
      const SDK = window[SDK_GLOBAL];
      if (!SDK || typeof SDK.init !== "function") throw new Error("Napster SDK unavailable");
      var initOptions = {
        layout: { type: "inline", mountContainer: stage },
        style: { view: "rectangle", accentColor: "#44d5bd" },
        onAvatarReady: function (isReady) {
          if (isReady === true) {
            if (avatar && typeof avatar.muteMic === "function") avatar.muteMic(); // re-assert speak-only
            hideFallback();
            reportReady();
            if (!DEMO_PROVISIONED) {
              flushSpeech(); // browser-narration fallback only
            }
          }
        },
        onData: function (evt) { handleSdkData(evt); },
        onError: function (err) { handleSdkError(err); },
      };
      if (DEMO_PROVISIONED) {
        // Puppeteer demo: the avatar must stay live for the whole scripted demo.
        initOptions.features = { inactiveTimeout: { enabled: false } };
      }
      avatar = await SDK.init(getAvatarToken, initOptions);
      if (typeof avatar.muteMic === "function") avatar.muteMic(); // speak-only
    } catch (e) {
      showFallback("Live avatar unavailable. Stand-in avatar only.");
    } finally {
      connecting = false;
    }
  }

  window.addEventListener("message", function (event) {
    if (event.origin !== window.location.origin) return;
    var msg = event.data || {};
    if (msg.type === "session" && typeof msg.sessionId === "string" && msg.sessionId) {
      sessionId = msg.sessionId;
      setTimeout(function () { connect(); }, STARTUP_DELAY_MS);
    } else if (msg.type === "disconnect") {
      disconnectAvatar();
    } else if (msg.type === "talk") {
      if (!DEMO_PROVISIONED || typeof msg.talkId !== "string" || typeof msg.text !== "string") return;
      if (!avatar || typeof avatar.sendCommand !== "function") return;
      activeTalkId = msg.talkId;
      try {
        avatar.sendCommand({
          type: "talk",
          data: { talkId: msg.talkId, text: msg.text, split: false },
        });
      } catch (e) { /* talk failure is surfaced by the parent timeout/onError */ }
    } else if (msg.type === "cancel") {
      activeTalkId = null;
      if (avatar && typeof avatar.sendCommand === "function") {
        try { avatar.sendCommand({ type: "cancel" }); } catch (e) {}
      }
    } else if (msg.type === "speak" && typeof msg.text === "string") {
      // Retained only for source compatibility with the Stage 11 contract.
      // The demo parent never sends speech; browser narration owns the audio.
      speak(msg.text);
    }
  });

  if (!DEMO_PROVISIONED && !AGENT_ID) {
    showFallback("Stand-in avatar: no Napster agent id configured.");
  }

  window.addEventListener("beforeunload", function () {
    if (avatar && typeof avatar.disconnect === "function") {
      try {
        console.log("[Napster] disconnecting " + AGENT + " avatar on unload");
        avatar.disconnect();
      } catch (e) {}
    }
  });

  function announceFrame() {
    if (window.parent && window.parent !== window) {
      window.parent.postMessage({ type: "frame-ready", agent: AGENT }, window.location.origin);
    }
  }

  announceFrame();
})();
</script>
</body>
</html>
"""


bp = Blueprint("avatar_frames", __name__)


def _demo_provisioned():
    """True only when all three demo credentials are present."""
    return all(
        (os.environ.get(name) or "").strip()
        for name in (
            "NAPSTER_DEMO_API_KEY",
            "NAPSTER_DEMO_ALEX_AGENT_ID",
            "NAPSTER_DEMO_DANA_AGENT_ID",
        )
    )


@bp.route("/avatar-frame")
def avatar_frame():
    """Serve one standalone Napster avatar harness (one SDK context per iframe)."""
    agent = (request.args.get("agent") or "").strip().lower()
    if agent not in ("alex", "dana"):
        return Response(
            "Unknown avatar agent. Use agent=alex or agent=dana.",
            status=400,
            mimetype="text/plain",
        )
    demo = _demo_provisioned()
    env_name = "NAPSTER_ALEX_AGENT_ID" if agent == "alex" else "NAPSTER_AGENT_ID"
    # Demo frames route by avatar; no vendor id is embedded in a demo document.
    agent_id = "" if demo else (os.environ.get(env_name) or "").strip()
    html = (
        AVATAR_FRAME_PAGE
        .replace("__AGENT__", agent)
        .replace("__AGENT_JSON__", json.dumps(agent))
        .replace("__AGENT_ID__", html_escape(agent_id, quote=True))
        .replace("__AGENT_ID_JSON__", json.dumps(agent_id))
        .replace("__DEMO_JSON__", "true" if demo else "false")
    )
    return Response(html, mimetype="text/html")

