# Android app - how to run

## 1. Start the backend on your PC (both must be running)
```
py src\api.py
```
Leave that window open. PostgreSQL must be running too.

## 2. Open the app in Android Studio
File -> Open -> select the `android` folder (not the project root).
Let Gradle sync finish (first time downloads dependencies, a few minutes).

## 3. Run
Pick a device:
* **Emulator** (easiest): works out of the box - the app is preconfigured
  to reach your PC at `http://10.0.2.2:5000`.
* **Physical phone**: phone + PC on the same Wi-Fi. Find your PC's IP with
  `ipconfig` (IPv4 Address), then edit `BASE_URL` at the top of
  `app/src/main/java/com/nycfood/explorer/Api.kt`, e.g.
  `http://192.168.1.23:5000/`. Windows Firewall may ask to allow Python - allow it.

Press the green Run button.

## Screens
* Search (typo-tolerant, uses the pg_trgm query)
* Restaurant profile - inspection history + violations + outdoor dining status
* City stats - outdoor dining vs hygiene (cross-source query) + top critical violations
