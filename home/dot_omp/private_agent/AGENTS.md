# Agent notes

## Browser automation: Tern's browser block

For browser automation, MUST use Tern's browser block, driven with
`tern browser '<json op>'`. `tern browser --help` lists every op. NEVER use
Chrome for Testing, the default managed browser, or the relay to the user's
regular Chrome.

The block is WebKit, with WebGL2 and a 1280×800 page. It needs a Tern window.
If `$TERN_PANE` is unset, or `tern browser` can't reach a window, MUST ask the
user to run the session in a Tern pane and wait for them.

1. **Open a parked block.** A parked block is never on screen. Make your
   pane its owner:
   `B=$(tern browser "{\"op\":\"open\",\"owner\":$TERN_PANE,\"url\":\"$URL\",\"show\":false}" | jq -r .ok.block)`.
   Use `"how":"beside"` instead of `"show":false` only when the user should
   watch.
2. **Wait for the page.** `open` and `goto` return before the page loads.
   Poll `{"op":"state","block":B}` until `.ok.loading` is `false`.
3. **Read and drive the page.**
   - **Read:** `{"op":"snapshot","block":B,"format":"text"}`.
   - **Act:** `{"op":"act","block":B,"action":"click","ref":"<ref>"}`.
     The actions are `click`, `fill`, `press`, `select`, `check`, `uncheck`,
     `hover` and `scroll`. Take refs from a snapshot.
   - **Script:** `{"op":"eval","block":B,"function":"() => …"}`.
   - **Raw input:** `{"op":"input","block":B,"events":[…]}`. Event types
     are `mouse`, `wheel`, `key` and `text`; the error messages name the
     fields each type needs.
4. **Screenshot:**
   `tern browser "{\"op\":\"capture\",\"block\":$B}" | jq -r .ok.data | base64 -d > shot.png`.
5. **Close:** `{"op":"close","block":B}`.

**Other people's blocks.** `{"op":"blocks"}` also lists the user's blocks.
Drive and close only the blocks you opened. To use one of the user's, ask
first, and hand it back with `{"op":"release","block":B}` when you're done.

**Real sessions.** Treat every page as a real user session: only perform
actions the user authorized.

**Logins.** If a site shows a login form or redirects to one, MUST pause.
Open that page in a visible block (`"how":"beside"`) and ask the user to log
in there. NEVER enter credentials, bypass a login, or create an auth session
yourself. Continue in that block once the user says it is ready.
