# DWP Mobile

The Flutter app is the worker/employer mobile client. The web-only tasking workspace and the Super Admin Portal are not included in this application.

## API targets

The API base URL is supplied at compile time through `DWP_API_URL`.

- Android emulator development defaults to `http://10.0.2.2:8000/api/v1`.
- For a paired Android phone, start the local Compose backend and run the following from `mobile`. Replace `SERIAL` with the connected device ID from `adb devices -l`.

```powershell
adb -s "SERIAL" reverse tcp:8000 tcp:8000
flutter run -d "SERIAL" --dart-define=DWP_API_URL=http://127.0.0.1:8000/api/v1
```

Repeat the reverse command after reconnecting wireless debugging. The installed debug app keeps its API URL. Verify the backend with `curl.exe http://127.0.0.1:8000/api/v1/listings/`. If listings load but a saved session is rejected, sign in again.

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
