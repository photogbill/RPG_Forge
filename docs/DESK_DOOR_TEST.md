# The desk's door test (BUILD 112 Part 0) — 2026-11-26

A throwaway connector (`forge/deskserver/door_test.py`, `door_test_open.bat`) with four tools — `ping`, `save_note`,
`save_picture`, `show_picture` — was put behind a cloudflared quick tunnel (2026.11.2, Apache-2.0, no account; a random
trycloudflare.com address with a long secret in its path) for about half an hour, added to the outside assistant's own app
as a custom connector, and tried from an ordinary chat. Every request and call is in `local/desk_door_test/calls.jsonl`
and `logs/desk_door_test_2026-11-26.log`. The door was shut afterwards; its address no longer exists.

Google's own pages were re-checked first (Gemini Apps Help "Connect & manage custom apps", and the Developer Mode guides
under developers.google.com/connected-apps/mcp). What changed since the plan was written: custom apps are added in the
ordinary web app (Settings → Connected Apps → Custom apps; the page now reads Connectors → **+ Custom**) and then work in
ordinary chats on the web and the phone; they need an adult, US, personal account with History on, English. Write actions
ask the person to confirm (the person may choose "always allow").

## The five questions

| # | Question | Answer |
|---|---|---|
| 1 | Ordinary chat, or only Developer Mode? | **Ordinary chat**, calling the app with **@**. No Developer Mode. **No sign-in was needed**: the app asked `/.well-known/oauth-protected-resource`, got 404, and connected without OAuth (user agent "Google"). It uses Streamable HTTP; plain JSON answers (`json_response`, stateless) work. |
| 2 | How much text; how long may a call run? | Text **into** a tool: a 29,349-character note arrived whole. Results **out**: 100 KB and 1 MB were sent without error (whether the app read to the end was not confirmed). Time: **about 60 s** — 55 s answered, 90 s failed with `DEADLINE_EXCEEDED` ("MCP request timed out"). |
| 3 | "Make a picture … and send it with save_picture" | **Nothing arrives.** The app said it has no access to a generated picture's bytes or a public link — only internal reference names (`watermarked_img_….jpg`, `image_generation_content/…`) — so it did not call the tool. A person's download is the way in; its file name is generic (`Gemini_Generated_Image_<random>.png`) and does not carry the internal name. |
| 4 | Can `show_picture` return a picture the app then describes? | **No.** The image part of a tool result was stripped on the app's side ("the image bytes … weren't passed through the MCP tool response"). It cannot judge our renders through a connector. (Untried: a link it would fetch itself; an embedded resource.) |
| 5 | Does it stay connected across days? | With no sign-in there is nothing to expire, but a quick tunnel's address changes every time it opens, so the app would need the new address each time. A **stable** address is what Part 3 must buy. |

## What it changed in the plan

- Pictures come in **by hand**: the seat makes them in its chat and calls `desk_picture` with the request id and its
  internal name, in order; the person downloads them into the seat's `pictures/_inbox/`; the forge pairs downloads with
  requests by order and the Picture requests board shows each guess for one click (or a drag onto another request).
- Every desk tool answers well inside a minute (search stops itself at 20 s); a read is a page of at most ~100 KB.
- Read-throughs 5 and 6 (film, a made track) wait: nothing visual or audible reaches the seat through a connector.
- Part 3's tunnel must give a fixed address. Under the licence rule: ngrok's agent is closed source and Tailscale's Windows
  client is closed source (and its free plan says non-commercial), so it is **cloudflared**, either a quick tunnel (free,
  no account, new address each time) or a named tunnel (free account + a domain on Cloudflare, about $10 a year).
