# VeMOtex для Android

Откройте именно `apps/android/` в Android Studio как самостоятельный проект. Gradle Wrapper 8.13, AGP 8.13.2, Kotlin 2.0.21, compile/target SDK 36, min SDK 24. Для Gradle используйте JDK 17 или 21. Создайте локальный `local.properties` со своим `sdk.dir` через Android Studio.

Из этой папки:

```sh
bash ./gradlew assembleDebug lintDebug testDebugUnitTest --console=plain
bash ./gradlew assembleRelease --console=plain
```

Windows: `gradlew.bat` с теми же задачами. Debug APK: `build/outputs/apk/debug/VEKTOR-Android-debug.apk`. Release: `build/outputs/apk/release/VEKTOR-Android-release-unsigned.apk`; подпись для распространения не настроена. Внутреннее имя Gradle-проекта и applicationId `ru.vomatix` сохранены, пользовательское название — VeMOtex.

Kotlin и нативные Views используют общие элементы оформления, XML-ресурсы и темы. Compose не добавлен. Нижняя навигация: прогоны, рейсы, эпизоды, маршруты, «Ещё» с адресом сервера и выходом. Нужен доверенный HTTPS API; HTTP запрещён. При смене адреса сессия сбрасывается.

Карта воспроизводит сохранённый JSONL. Загрузка показывает индикатор и допускает отмену. При сворачивании воспроизведение останавливается. Статусы обновляются каждые 5 секунд, координаты работающего пакетного прогона недоступны. Фоновый JobScheduler проверяет уведомления примерно раз в 15 минут; постоянного push нет. Приложение не подключено к физической платформе.

Полная инструкция и результаты текущих проверок находятся в корневом `README.md` и `docs/VEMOTEX_UPDATE.md`.

## Минималистичный UI (05.10.2026)

Светлые панели, графитовые действия, зелёный акцент и новый знак из `VeMOtex-logo.svg`. Карта автоматически вписывает геометрию площадки и записанный путь; текущая цель выделена. Перемещение — одним пальцем, масштаб — двумя, двойное касание увеличивает карту. Доступны кнопки масштаба и сброса, переключатели зон и оценки положения. Серверный протокол и авторизация сохранены.

Для отдельной установки, которая не заменяет основное приложение, используйте `-PuiPreview`:

```sh
bash ./gradlew assembleDebug assembleDebugAndroidTest -PuiPreview --console=plain
adb install -r build/outputs/apk/debug/VEKTOR-Android-debug.apk
adb install -r build/outputs/apk/androidTest/debug/VEKTOR-Android-debug-androidTest.apk
adb shell pm grant ru.vomatix.uipreview android.permission.POST_NOTIFICATIONS
adb shell am instrument -w -e class ru.vomatix.MapInteractionTest ru.vomatix.uipreview.test/androidx.test.runner.AndroidJUnitRunner
```

Тест карты использует выборку кадров реального сохранённого `01_clear`, проверяет масштаб, перемещение, pinch, сброс, слои и переход к рейсам. Он рассчитан на чистый preview-клиент без серверной сессии. Обычная сборка без `-PuiPreview` сохраняет applicationId `ru.vomatix`. Итоговые APK собираются без preview-флага.
