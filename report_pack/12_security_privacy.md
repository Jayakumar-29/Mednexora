# 12 – Security & Privacy Architecture (`MedNexora`)

*Frozen Reference Commit: `aa8755f01ff37429da61a500d1e45483cc3b1d8b` (`aa8755f`)*

## 1. Authentication, Password & Session Mechanisms
- **Passwords**: Hashed with per-user salted **`bcrypt`** (`hash_password` / `verify_password` in `backend/app/core/security.py`). No plaintext passwords stored.
- **Tokens**: Signed **JWT (`HS256`, `PyJWT`)** carrying `sub` (username/user identifier), `role`, `iat`, and `exp` (`ACCESS_TOKEN_EXPIRE_MINUTES = 1440` / 24 hours).
- **OTP Protection**: 6-digit OTPs generated with `secrets.choice` and stored as salted SHA-256 hashes (`otp_verifications.otp_hash`) with `60s` cooldown and `5/hour` cap.

## 2. Role-Based Access Control (RBAC)
FastAPI dependency guards (`backend/app/api/deps.py`) enforce strict portal boundaries across 4 roles (`UserRole` in `models/user.py`):
- `patient`: Access only own appointments, locations, converted Rx, notifications, and consultation-gated feedback.
- `doctor`: Access only patients/appointments authorized for that doctor's hospital/caseload; protected against modifying ML waiting-time model weights.
- `receptionist`: Strictly isolated to assigned `receptionist.hospital_id`; blocked from clinical diagnosis or independent emergency severity triage (`Part 3.10` rule).
- `admin`: Permission-checked governance console (`ALL_PERMISSION_KEYS`); blocked from unrestricted browsing of sensitive clinical prescriptions/diagnoses outside authorized oversight.

## 3. Data Protection & Audit Trails
- **Operational ML Isolation**: `FeatureEngineeringService` explicitly excludes free-text symptoms, medical notes, and patient PII from waiting-time feature vectors.
- **Audit Logging**:
  - `admin_audit_logs`: Records `admin_id`, `admin_username`, `action`, `module`, `entity_type`, `entity_id`, `detail`, `action_status`, and timestamp.
  - `receptionist_session_logs`: Records front-desk booking, check-in, and emergency coordination events per receptionist.
  - `doctor_session_logs`: Tracks doctor session logins and security preference events.
  - `emergency_status_history` & `appointment_history`: Immutable status transition records storing `changed_by_user_id` & `changed_by_role`.
- **Secret Management**: `.env` and `frontend/.env.local` are ignored by `.gitignore`; scan of all `295` git objects (`report_pack/raw_logs/part_a9_git_secret_scan.txt`) confirmed **zero real secrets in git history** (only `backend/.env.example` placeholder strings).

## 4. Known Security Weaknesses & Production Hardening Gaps
1. **Default Fallback JWT Key**: `Settings.SECRET_KEY` in `backend/app/core/config.py` defaults to a static development string (`"mednexora_super_secret_..."`) if `SECRET_KEY` is omitted from `.env`. Must be overridden with a CSPRNG secret before deployment.
2. **24-Hour Stateless JWT Lifetime**: No server-side JWT revocation blocklist on `/api/auth/logout` (relies on client token discard + expiry).
3. **2FA Storage Only**: `doctors.two_factor_enabled` flag exists in settings, without live TOTP / hardware authenticator verification challenge during `/api/auth/login`.
4. **No HTTP Rate Limiter Middleware on Login**: Only OTP endpoints enforce hourly/cooldown limits; `/api/auth/login` lacks IP brute-force throttling middleware.
5. **Local SQLite Concurrency Ceiling**: Development runs on single-file SQLite rather than hardened TLS-encrypted PostgreSQL with row-level encryption.
