"""Unity PS5 player shader extraction (engine level, no title knowledge): reads the compiled guest
programs out of a player's own game files (UnityFS bundles, player data files, executables) and writes
the per-player code store (KYCODE1) that resolves a pipeline list's `<runtime>` shaders.
Everything it produces is game-derived and stays on the player's machine."""
