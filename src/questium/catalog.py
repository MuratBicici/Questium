"""What can be found besides apps and files: Windows' settings pages, a few commands, and web shortcuts.

Each entry: (id, {language: (title, subtitle)}, glyph, words to find it by, action). The words are in both languages.
"""

from urllib.parse import quote


def _s(uri, glyph, en, tr, words):
    return (f"setting:{uri}", {"en": en, "tr": tr}, glyph, words, ("open", uri))


SETTINGS = [
    _s("ms-settings:network-wifi", "wifi", ("Wi-Fi", "Network & internet"), ("Wi-Fi", "Ağ ve internet"), "wifi wireless kablosuz internet ağ network"),
    _s("ms-settings:bluetooth", "bluetooth", ("Bluetooth", "Bluetooth & devices"), ("Bluetooth", "Bluetooth ve cihazlar"), "headphones pair kulaklık cihaz eşleştir"),
    _s("ms-settings:display", "display", ("Display", "Resolution, scale, refresh rate"), ("Ekran", "Çözünürlük, ölçek, yenileme hızı"), "monitor resolution hz scale monitör çözünürlük ölçek"),
    _s("ms-settings:nightlight", "moon", ("Night light", "Display"), ("Gece ışığı", "Ekran"), "night light blue light mavi ışık"),
    _s("ms-settings:sound", "sound", ("Sound settings", "Output and input devices"), ("Ses ayarları", "Çıkış ve giriş cihazları"), "sound speaker headphones microphone hoparlör kulaklık mikrofon"),
    _s("ms-settings:notifications", "bell", ("Notifications", "System"), ("Bildirimler", "Sistem"), "notifications do not disturb rahatsız etme"),
    _s("ms-settings:powersleep", "power", ("Power & battery", "System"), ("Güç ve pil", "Sistem"), "power battery sleep plan pil batarya uyku güç planı"),
    _s("ms-settings:storagesense", "disk", ("Storage", "Disk space"), ("Depolama", "Disk alanı"), "storage disk cleanup space temizlik yer"),
    _s("ms-settings:appsfeatures", "apps", ("Installed apps", "Uninstall or change"), ("Yüklü uygulamalar", "Kaldır ya da değiştir"), "apps programs uninstall remove program kaldır sil"),
    _s("ms-settings:defaultapps", "star", ("Default apps", "Apps"), ("Varsayılan uygulamalar", "Uygulamalar"), "default browser varsayılan tarayıcı"),
    _s("ms-settings:startupapps", "rocket", ("Startup apps", "Apps that start with Windows"), ("Başlangıç uygulamaları", "Açılışta çalışanlar"), "startup boot açılış"),
    _s("ms-settings:windowsupdate", "update", ("Windows Update", "Updates"), ("Windows Update", "Güncellemeler"), "update güncelleme"),
    _s("ms-settings:personalization", "brush", ("Personalization", "Theme and background"), ("Kişiselleştirme", "Tema ve arka plan"), "personalization theme background tema arka plan"),
    _s("ms-settings:colors", "palette", ("Colors", "Personalization"), ("Renkler", "Kişiselleştirme"), "colors accent dark light vurgu rengi koyu açık"),
    _s("ms-settings:lockscreen", "lock", ("Lock screen", "Personalization"), ("Kilit ekranı", "Kişiselleştirme"), "lock screen kilit"),
    _s("ms-settings:taskbar", "taskbar", ("Taskbar settings", "Personalization"), ("Görev çubuğu ayarları", "Kişiselleştirme"), "taskbar görev çubuğu"),
    _s("ms-settings:mousetouchpad", "mouse", ("Mouse", "Bluetooth & devices"), ("Fare", "Bluetooth ve cihazlar"), "mouse pointer speed imleç hız"),
    _s("ms-settings:devices-touchpad", "touchpad", ("Touchpad", "Bluetooth & devices"), ("Dokunmatik yüzey", "Bluetooth ve cihazlar"), "touchpad trackpad"),
    _s("ms-settings:typing", "keyboard", ("Typing", "Time & language"), ("Klavye ve yazma", "Saat ve dil"), "typing keyboard klavye yazma"),
    _s("ms-settings:regionlanguage", "globe", ("Language & region", "Time & language"), ("Dil ve bölge", "Saat ve dil"), "language region keyboard layout dil bölge klavye düzeni"),
    _s("ms-settings:dateandtime", "clock", ("Date & time", "Time & language"), ("Tarih ve saat", "Saat ve dil"), "date time zone tarih saat dilimi"),
    _s("ms-settings:network-vpn", "shield", ("VPN", "Network & internet"), ("VPN", "Ağ ve internet"), "vpn"),
    _s("ms-settings:network-mobilehotspot", "link", ("Mobile hotspot", "Network & internet"), ("Mobil etkin nokta", "Ağ ve internet"), "hotspot share internet paylaş"),
    _s("ms-settings:network-proxy", "network", ("Proxy", "Network & internet"), ("Proxy", "Ağ ve internet"), "proxy vekil sunucu"),
    _s("ms-settings:printers", "printer", ("Printers & scanners", "Bluetooth & devices"), ("Yazıcılar", "Bluetooth ve cihazlar"), "printer scanner yazıcı tarayıcı"),
    _s("ms-settings:camera", "camera", ("Camera", "Bluetooth & devices"), ("Kamera", "Bluetooth ve cihazlar"), "camera webcam kamera"),
    _s("ms-settings:privacy", "shield", ("Privacy & security", "Permissions"), ("Gizlilik ve güvenlik", "İzinler"), "privacy security permissions gizlilik güvenlik izin"),
    _s("windowsdefender:", "shield", ("Windows Security", "Virus & threat protection"), ("Windows Güvenliği", "Virüs ve tehdit koruması"), "defender antivirus virus antivirüs virüs"),
    _s("ms-settings:signinoptions", "key", ("Sign-in options", "Accounts"), ("Oturum açma", "Hesaplar"), "pin fingerprint hello password parmak izi parola"),
    _s("ms-settings:gaming-gamemode", "game", ("Game Mode", "Gaming"), ("Oyun modu", "Oyun"), "game mode oyun"),
    _s("ms-settings:clipboard", "clipboard", ("Clipboard settings", "Turn on clipboard history"), ("Pano ayarları", "Pano geçmişini aç"), "clipboard history pano geçmiş"),
    _s("ms-settings:about", "info", ("About", "This computer"), ("Bilgisayar hakkında", "Sistem bilgisi"), "about ram processor version name hakkında işlemci sürüm ad"),
    _s("ms-settings:easeofaccess", "access", ("Accessibility", "Settings"), ("Erişilebilirlik", "Ayarlar"), "accessibility erişilebilirlik"),
    _s("ms-settings:developers", "code", ("For developers", "System"), ("Geliştirici ayarları", "Sistem"), "developer wsl geliştirici"),
    _s("shell:Downloads", "folder", ("Downloads", "Folder"), ("İndirilenler", "Klasör"), "downloads indirilenler indirme"),
    _s("shell:Desktop", "folder", ("Desktop", "Folder"), ("Masaüstü", "Klasör"), "desktop masaüstü"),
    _s("shell:Personal", "folder", ("Documents", "Folder"), ("Belgeler", "Klasör"), "documents files belgeler dosyalar"),
    _s("shell:My Pictures", "folder", ("Pictures", "Folder"), ("Resimler", "Klasör"), "pictures photos resimler fotoğraf"),
    ("setting:control", {"en": ("Control Panel", "Classic settings"), "tr": ("Denetim Masası", "Klasik ayarlar")}, "sliders", "control panel denetim masası", ("run", ["control.exe"])),
    ("setting:devices", {"en": ("Device Manager", "Drivers"), "tr": ("Aygıt Yöneticisi", "Sürücüler")}, "chip", "device manager driver aygıt sürücü", ("open", "devmgmt.msc")),
    ("setting:tasks", {"en": ("Task Manager", "Running apps"), "tr": ("Görev Yöneticisi", "Çalışan uygulamalar")}, "chart", "task manager process görev işlem", ("open", "taskmgr.exe")),
    ("setting:snip", {"en": ("Snipping Tool", "Capture part of the screen"), "tr": ("Ekran alıntısı", "Ekranın bir parçasını yakala")}, "scissors",
     "screenshot snip capture ekran görüntüsü alıntı", ("open", "ms-screenclip:")),
]

COMMANDS = [
    ("command:lock", {"en": ("Lock", "Computer"), "tr": ("Kilitle", "Bilgisayar")}, "lock", "lock kilit", ("power", "lock")),
    ("command:sleep", {"en": ("Sleep", "Computer"), "tr": ("Uyku", "Bilgisayar")}, "moon", "sleep uyku uyut", ("power", "sleep")),
    ("command:restart", {"en": ("Restart", "Computer"), "tr": ("Yeniden başlat", "Bilgisayar")}, "restart", "restart reboot yeniden başlat", ("power", "restart")),
    ("command:shutdown", {"en": ("Shut down", "Computer"), "tr": ("Bilgisayarı kapat", "Bilgisayar")}, "power", "shutdown turn off kapat", ("power", "shutdown")),
    ("command:trash", {"en": ("Empty the Recycle Bin", "Windows asks first"), "tr": ("Geri dönüşüm kutusunu boşalt", "Windows onay ister")}, "trash",
     "recycle bin empty trash çöp geri dönüşüm sil", ("trash", "")),
]
CONFIRM = {"command:sleep", "command:restart", "command:shutdown"}  # a second Enter

WEB = {"g": ("Google", "https://www.google.com/search?q={}"), "yt": ("YouTube", "https://www.youtube.com/results?search_query={}"),
       "ddg": ("DuckDuckGo", "https://duckduckgo.com/?q={}"), "bing": ("Bing", "https://www.bing.com/search?q={}"),
       "gh": ("GitHub", "https://github.com/search?q={}"), "w": ("Wikipedia", "https://{lang}.wikipedia.org/w/index.php?search={}"),
       "r": ("Reddit", "https://www.reddit.com/search/?q={}"), "mal": ("MyAnimeList", "https://myanimelist.net/search/all?q={}"),
       "çev": ("Translate", "https://translate.google.com/?sl=auto&tl={lang}&text={}"), "harita": ("Maps", "https://www.google.com/maps/search/{}")}
WEB["cev"] = WEB["çev"]
ENGINES = {"google": "g", "duckduckgo": "ddg", "bing": "bing"}  # for words that match nothing else
WEB["map"] = WEB["maps"] = WEB["harita"]


def web_address(shortcut: str, words: str, language: str) -> str:
    return WEB[shortcut][1].replace("{lang}", language).format(quote(words))
