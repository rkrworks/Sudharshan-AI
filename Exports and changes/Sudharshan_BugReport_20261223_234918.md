# 🐞 Sudharshan AI (Alpha v0.9) Diagnostic Bug Report
- **Generated At**: 2026-12-23T18:19:18.975111+00:00
- **Python Version**: 3.14.7 (AMD64)
- **Host Platform**: Windows 11
- **Display Server**: N/A
- **Input Backend**: SendInput (user32.dll)

## 1. User Description
local model slow on older cpu

## 2. Platform Capabilities
```json
{
  "os": "Windows",
  "voice_capture": false,
  "tts_streaming": true,
  "native_screen_capture": true,
  "input_injection_backend": "SendInput (user32.dll)",
  "window_management": "EnumWindows / SetForegroundWindow",
  "keyring_backend": "Windows DPAPI (CryptProtectData)",
  "tray_integration": true,
  "auto_start_support": true,
  "quarantine_supported": true
}
```

## 3. Recent Audit Logs (Sanitized)
```json
[
  {
    "id": 2,
    "timestamp": "2026-12-23T18:19:18.866199+00:00",
    "action_type": "click_point",
    "target_paths": [],
    "outcome": "simulated_dry_run",
    "auto_approve_active": true,
    "undo_plan_id": "",
    "details": {
      "x": 50,
      "y": 75
    }
  },
  {
    "id": 1,
    "timestamp": "2026-12-23T18:19:17.834499+00:00",
    "action_type": "file_operation",
    "target_paths": [
      "/test/doc.pdf"
    ],
    "outcome": "success",
    "auto_approve_active": false,
    "undo_plan_id": "",
    "details": {}
  }
]
```

---
*Note: Secrets, passwords, and user private credentials are strictly excluded from this report.*