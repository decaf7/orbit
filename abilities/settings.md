# System Settings
words: settings, system settings, preferences, wifi, bluetooth, display, sound, keyboard, trackpad, wallpaper, battery, notifications, privacy, permission, dark mode, language, startup, login items, اعدادات, الإعدادات, واي فاي, بلوتوث, شاشة, صوت, كيبورد, خلفية, بطارية, اشعارات, خصوصية, لغة

Without opening anything (first choice)
- Volume: osascript -e 'set volume output volume 40' ; dark mode: osascript -e 'tell application "System Events" to tell appearance preferences to set dark mode to true'
- Wi-Fi: networksetup -setairportpower en0 on ; speed: networkQuality -s
- Wallpaper: osascript -e 'tell application "System Events" to set picture of every desktop to "/path/pic.jpg"'
- Keep awake for an hour: caffeinate -d -t 3600 & ; battery: pmset -g batt ; the Mac itself: mac_facts()
- Dock left: defaults write com.apple.dock orientation left && killall Dock. Tell him the old value.
- A Focus: only through a shortcut he has made: shortcut("name").

Open the right page: open "x-apple.systempreferences:ID" (IDs read from this macOS; that each opens its page is unverified)
- Wi-Fi com.apple.wifi-settings-extension ; Bluetooth com.apple.BluetoothSettings ; Network com.apple.Network-Settings.extension
- Displays com.apple.Displays-Settings.extension ; Sound com.apple.Sound-Settings.extension ; Wallpaper com.apple.Wallpaper-Settings.extension
- Appearance com.apple.Appearance-Settings.extension ; Desktop & Dock com.apple.Desktop-Settings.extension ; Control Center com.apple.ControlCenter-Settings.extension
- Keyboard com.apple.Keyboard-Settings.extension ; Trackpad com.apple.Trackpad-Settings.extension ; Mouse com.apple.Mouse-Settings.extension
- Notifications com.apple.Notifications-Settings.extension ; Focus com.apple.Focus-Settings.extension ; Screen Time com.apple.Screen-Time-Settings.extension
- Battery com.apple.Battery-Settings.extension ; Lock Screen com.apple.Lock-Screen-Settings.extension ; Storage com.apple.settings.Storage
- Login Items com.apple.LoginItems-Settings.extension ; Software Update com.apple.Software-Update-Settings.extension
- Language & Region com.apple.Localization-Settings.extension ; Date & Time com.apple.Date-Time-Settings.extension
- Printers com.apple.Print-Scan-Settings.extension ; Users com.apple.Users-Groups-Settings.extension ; Accessibility com.apple.Accessibility-Settings.extension
- Privacy & Security com.apple.settings.PrivacySecurity.extension ; one part of it: add ?Privacy_ScreenCapture, ?Privacy_Accessibility, ?Privacy_Microphone, ?Privacy_FilesAndFolders
Or type into the search field at the top left of System Settings.

Then: wait for the page's title, press_text the switch. Read its state first; it may be right already. Say the old value, so it can go back.

Only he does: anything that asks for his password or fingerprint, passwords, Apple Account, FileVault, Gatekeeper ("Open Anyway"), firewall off,
giving an app Accessibility (from macOS 27.3 on "System & App Protection Override"), Screen Recording or Full Disk Access. Open the page, show him the switch with annotate, wait.
It worked when the switch or value on the page reads as he wanted.
