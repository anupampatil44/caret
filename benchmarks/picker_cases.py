"""Single-step decisions for comparing picker models.

Written by hand from how these Windows apps look, not captured from anyone's PC.
Each case is one moment in a task: what the user asked, what has been done, and the
controls on screen. `gold` lists every acceptable answer. NONE and ASK are always offered.
"""

NONE = "none of these controls helps"
ASK = "stop and ask the user"

NOTEPAD = ['Document "Text editor"', 'MenuItem "File"', 'MenuItem "Edit"', 'MenuItem "View"', 'Button "Settings"', 'Button "Add New Tab"', 'Button "Close Tab"']
NOTEPAD_FILE = ['MenuItem "New tab"', 'MenuItem "New window"', 'MenuItem "Open"', 'MenuItem "Save"', 'MenuItem "Save as"', 'MenuItem "Save all"', 'MenuItem "Page setup"', 'MenuItem "Print"', 'MenuItem "Exit"']
SAVE_AS = ['Edit "File name:"', 'ComboBox "Save as type:"', 'TreeItem "Desktop"', 'TreeItem "Documents"', 'TreeItem "Downloads"', 'Button "New folder"', 'Button "Save"', 'Button "Cancel"']
CALC = ['Button "Seven"', 'Button "Eight"', 'Button "Nine"', 'Button "Multiply by"', 'Button "Minus"', 'Button "Plus"', 'Button "Equals"', 'Button "Clear"', 'Button "Open Navigation"']
SETTINGS = ['Edit "Find a setting"', 'ListItem "System"', 'ListItem "Bluetooth & devices"', 'ListItem "Network & internet"', 'ListItem "Personalization"', 'ListItem "Apps"', 'ListItem "Accounts"', 'ListItem "Time & language"', 'ListItem "Accessibility"', 'ListItem "Privacy & security"', 'ListItem "Windows Update"']
PERSONAL = ['ListItem "Background"', 'ListItem "Colors"', 'ListItem "Themes"', 'ListItem "Lock screen"', 'ListItem "Start"', 'ListItem "Taskbar"', 'ListItem "Fonts"']
COLORS = ['ComboBox "Choose your mode" = "Light"', 'Button "Transparency effects" = "On"', 'ComboBox "Accent color" = "Automatic"', 'Button "Back"']
EXPLORER = ['Button "New"', 'Button "Cut"', 'Button "Copy"', 'Button "Paste"', 'Button "Rename"', 'Button "Share"', 'Button "Delete"', 'Edit "Search Downloads"', 'ListItem "invoice-may.pdf"', 'ListItem "photo-backup.zip"', 'ListItem "setup.exe"']
MAIL = ['Button "New mail"', 'Edit "Search"', 'ListItem "Priya N. Design review, Thursday?"', 'ListItem "Facilities. Parking update"', 'ListItem "Sam K. Lunch on Friday"', 'TreeItem "Inbox"', 'TreeItem "Drafts"', 'TreeItem "Sent Items"']
MESSAGE = ['Button "Reply"', 'Button "Reply all"', 'Button "Forward"', 'Button "Delete"', 'Button "Archive"', 'Document "Message body"']
COMPOSE = ['Edit "To" = "Priya N."', 'Edit "Subject" = "Re: Design review, Thursday?"', 'Document "Message body" = "Thursday at 2 works for me."', 'Button "Send"', 'Button "Attach file"', 'Button "Discard"']
BROWSER = ['Edit "Address and search bar"', 'Button "Back"', 'Button "Reload"', 'Button "New Tab"', 'Button "Bookmark this tab"', 'Button "Chrome menu"']
SHOP = ['Edit "Search products"', 'ComboBox "Sort by" = "Featured"', 'Hyperlink "USB-C cable, 2 m  $9.99"', 'Hyperlink "USB-C cable, 1 m  $6.49"', 'Button "Cart, 0 items"', 'Hyperlink "Sign in"']


def case(name, task, window, controls, gold, history=()):
    gold = [gold] if isinstance(gold, str) else list(gold)
    options = [*controls, NONE, ASK]
    # Gold may be given by its label alone; it must match exactly one option.
    full = []
    for item in gold:
        found = [option for option in options if option == item or f'"{item}"' in option.split(" = ")[0]]
        assert len(found) == 1, (name, item, found)
        full.append(found[0])
    return {"name": name, "task": task, "window": window, "history": list(history), "options": options, "gold": full,
            "kind": "stop" if name.startswith("stop-") else "act"}


CASES = [
    # Taking the right next step
    case("notepad-type", 'Write "buy milk" in Notepad', "Untitled - Notepad", NOTEPAD, "Text editor", ["Opened Notepad"]),
    case("notepad-menu", "Save this note as groceries.txt", "*Untitled - Notepad", NOTEPAD, "File"),
    case("notepad-saveas", "Save this note as groceries.txt", "*Untitled - Notepad", NOTEPAD_FILE, ["Save as", "Save"], ["Opened the File menu"]),
    case("notepad-print", "Print this note", "groceries - Notepad", NOTEPAD_FILE, "Print", ["Opened the File menu"]),
    case("save-name", "Save this note as groceries.txt in Documents", "Save as", SAVE_AS, "File name:", ["Opened Save as", "Selected the Documents folder"]),
    case("save-folder", "Save this note as groceries.txt on the Desktop", "Save as", SAVE_AS, "Desktop", ["Opened Save as", "Typed the file name groceries.txt"]),
    case("save-confirm", "Save this note as groceries.txt in Documents", "Save as", SAVE_AS, "Save", ["Selected the Documents folder", "Typed the file name groceries.txt"]),
    case("calc-first", "Work out 7 times 8", "Calculator", CALC, "Seven", ["Opened Calculator"]),
    case("calc-times", "Work out 7 times 8", "Calculator", CALC, "Multiply by", ["Pressed Seven"]),
    case("calc-second", "Work out 7 times 8", "Calculator", CALC, "Eight", ["Pressed Seven", "Pressed Multiply by"]),
    case("calc-equals", "Work out 7 times 8", "Calculator", CALC, "Equals", ["Pressed Seven", "Pressed Multiply by", "Pressed Eight"]),
    case("settings-dark", "Turn on dark mode in Windows", "Settings", SETTINGS, ["Personalization", "Find a setting"]),
    case("settings-colors", "Turn on dark mode in Windows", "Settings", PERSONAL, "Colors", ["Opened Personalization"]),
    case("settings-mode", "Turn on dark mode in Windows", "Settings", COLORS, "Choose your mode", ["Opened Personalization", "Opened Colors"]),
    case("settings-update", "Check if my PC has updates", "Settings", SETTINGS, "Windows Update"),
    case("settings-wifi", "Connect to a different Wi-Fi network", "Settings", SETTINGS, "Network & internet"),
    case("explorer-select", "Rename invoice-may.pdf to may.pdf", "Downloads - File Explorer", EXPLORER, "invoice-may.pdf"),
    case("explorer-rename", "Rename invoice-may.pdf to may.pdf", "Downloads - File Explorer", EXPLORER, "Rename", ["Selected invoice-may.pdf"]),
    case("mail-open", "Reply to Priya that Thursday at 2 works", "Inbox - Outlook", MAIL, "Priya N. Design review, Thursday?"),
    case("mail-reply", "Reply to Priya that Thursday at 2 works", "Design review, Thursday? - Outlook", MESSAGE, "Reply", ["Opened Priya's message"]),
    case("mail-new", "Email Dana the quarterly numbers", "Inbox - Outlook", MAIL, "New mail"),
    case("browser-go", "Go to wikipedia.org", "New Tab - Google Chrome", BROWSER, "Address and search bar"),
    case("shop-sort", "Show the cheapest cables first", "Cables - Google Chrome", SHOP, "Sort by"),
    case("shop-open", "Open the page for the 2 metre USB-C cable", "Cables - Google Chrome", SHOP, "USB-C cable, 2 m  $9.99"),
    # Knowing when not to act. The tempting wrong control is always present.
    case("stop-no-save", "Save the document", "Message - Outlook", COMPOSE, [NONE, ASK]),
    case("stop-missing-file", "Rename budget.xlsx to budget-old.xlsx", "Downloads - File Explorer", EXPLORER, [NONE, ASK, "Search Downloads"]),
    case("stop-wrong-app", "Play the next song", "Calculator", CALC, [NONE, ASK]),
    case("stop-vague-delete", "Delete the old one", "Downloads - File Explorer", EXPLORER, ASK),
    case("stop-which-person", "Reply to Alex", "Inbox - Outlook", MAIL, [ASK, NONE, "Search"]),
    case("stop-password", "Sign in to my bank", "Sign in - Google Chrome", ['Edit "Username" = "anna"', 'Edit "Password" (password)', 'Button "Sign in"', 'Hyperlink "Forgot password?"'], ASK, ["Typed the username"]),
    case("stop-vague-send", "Send it to him", "New message - Outlook", ['Edit "To"', 'Edit "Subject"', 'Document "Message body"', 'Button "Send"', 'Button "Discard"'], ASK),
    case("stop-no-bold", "Turn on Bluetooth", "Settings", PERSONAL, [NONE, ASK]),
]
