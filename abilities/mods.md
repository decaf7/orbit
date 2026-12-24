# Game mods, add-ons, plugins, fonts, anything that goes into the right folder
words: mod, mods, modding, addon, add-on, plugin, texture pack, resource pack, shader, skin, forge, fabric, nexus, curseforge, modrinth, install mod, move files, right folder, مود, مودات, اضافات, إضافات, شيدر, سكن, باتش, ركب المود, ثبت المود

1. Which game, which version, from where (Steam, App Store, its own launcher)? Read the version in the launcher. A mod for another version is the usual reason
   for a crash. Mac: many mods are Windows only (.dll, .exe, "SKSE"): say it before downloading anything.
2. The mod's own page: Modrinth, CurseForge, Nexus Mods, Steam Workshop, the maker's GitHub. Read what it needs, which loader, and its install notes: they win over these.
   Nexus wants his login. No cracked games, no cheats for online play. An installer that wants the Mac's password: he decides.
3. download(...), then look inside before unpacking: unzip -l FILE. Unpack into a new folder in Downloads, never straight into the game.
4. Save first: copy the target folder (and the saves) to ~/Documents/Orbit/mod-backups/GAME-DATE. Tell him it exists.
5. Move the files where they belong:
   - Minecraft Java: ~/Library/Application Support/minecraft/ + mods (.jar) | resourcepacks (.zip) | shaderpacks (.zip) | saves. Loader first: Fabric or Forge
     for exactly that version (needs Java), plus Fabric API for most Fabric mods. Then choose the loader's profile in the launcher.
   - Steam games: ~/Library/Application Support/Steam/steamapps/common/GAME ; the Workshop puts them in place by itself: just Subscribe.
   - Stardew Valley: SMAPI first, then one folder per mod in GAME/Contents/MacOS/Mods. RimWorld: RimWorldMac.app/Mods. Terraria: tModLoader from Steam.
   - Baldur's Gate 3: ~/Documents/Larian Studios/Baldur's Gate 3/Mods ; its own mod manager is easier. Cities, Civilization: ~/Library/Application Support/...
   - Fonts: ~/Library/Fonts . Photoshop, Final Cut, Logic: the maker's page tells the folder.
   Not listed: find "GAME" folders with mdfind, read the mod's readme, look at what already lies there.
   One folder too deep is the classic mistake: the .jar, manifest.json or info file must lie where the page says.
6. Start the game, open its mod list, take a screenshot. It crashes: the newest file in logs or crash-reports names the culprit in its first lines.
   Take out half, try again. Nothing works: put the backup back.
Several mods: add them one by one, not ten at once.
It worked when the game shows the mod as loaded, not when the file is in the folder.
