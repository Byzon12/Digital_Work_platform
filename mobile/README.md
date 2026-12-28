# DWP Mobile

The Flutter app is the worker/employer mobile client. The web-only tasking workspace and the Super Admin Portal are not included in this application.

## API targets

The API base URL is supplied at compile time through `DWP_API_URL`.

- Android emulator development defaults to `http://10.0.2.2:8000/api/v1`.
- For a staging run, pass the staging HTTPS API URL:

```powershell
flutter run --dart-define=DWP_API_URL=https://<staging-api-domain>/api/v1
```

Build an Android release against staging with:

```powershell
flutter build apk --release --dart-define=DWP_API_URL=https://<staging-api-domain>/api/v1
```

Replace the domain only after the Railway staging API is deployed and verified. Do not commit credentials or `.env` values to Flutter build configuration.

## Local checks

```powershell
flutter analyze
flutter test
```
