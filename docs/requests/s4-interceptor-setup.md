# Interceptor setup (one time)

Why: the project rules require web output to be verified in a real browser through Interceptor.

1. Quit nothing. Open Chrome and pick (or create) one profile just for testing. Profiles on this machine: Default, Profile 1 (circle.co), Profile 2, Profile 4. None has the extension yet.
2. In that profile, open `chrome://extensions`, turn on Developer mode, click Load unpacked, choose `~/.claude/skills/Interceptor/Extension/`.
3. Click the Interceptor toolbar icon, set Context ID to `interceptor-test`, Save.
4. Tell S4 which profile folder you used (for example `Profile 4`) so S4 can set `INTERCEPTOR_TEST_CHROME_PROFILE` and relaunch it alone next time.
