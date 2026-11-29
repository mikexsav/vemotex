package ru.vomatix

import android.app.NotificationManager
import android.app.PendingIntent
import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import java.net.HttpURLConnection
import java.net.URL
import kotlin.concurrent.thread

/** Periodic best-effort alerts. amr-sim writes its log only after a batch run ends. */
class RouteNotificationJob : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        thread(name = "vector-notifications") {
            try {
                val prefs = getSharedPreferences("vektor", Context.MODE_PRIVATE)
                val token = prefs.getString("session", "") ?: ""
                val code = prefs.getString("employee_code", "") ?: ""
                if (token.isNotEmpty() && code.isNotEmpty() &&
                    (Build.VERSION.SDK_INT < 33 || checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)) {
                    val base = (prefs.getString("server", "https://194.67.113.113") ?: "").trimEnd('/')
                    val connection = URL(base + "/api/notifications").openConnection() as HttpURLConnection
                    val data = try {
                        connection.connectTimeout = 10000
                        connection.readTimeout = 15000
                        connection.setRequestProperty("Authorization", "Bearer $token")
                        if (connection.responseCode != 200) null
                        else JSONArray(connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() })
                    } finally { connection.disconnect() }
                    if (data != null) {
                        val previous = prefs.getInt("last_notification_$code", 0)
                        var newest = previous
                        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                        for (i in 0 until data.length()) {
                            val item = data.getJSONObject(i)
                            val id = item.getInt("id")
                            newest = maxOf(newest, id)
                            val kind = item.getString("kind")
                            if (id <= previous || kind !in listOf("intervention", "confirmation")) continue
                            val intent = PendingIntent.getActivity(this, id, Intent(this, MainActivity::class.java),
                                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
                            val message = item.getString("message")
                            val notification = NotificationCompat.Builder(this, "vector_alerts")
                                .setSmallIcon(android.R.drawable.ic_dialog_alert)
                                .setContentTitle(if (kind == "intervention") "VeMOtex · требуется вмешательство" else "VeMOtex · подтвердите возврат")
                                .setContentText(message).setStyle(NotificationCompat.BigTextStyle().bigText(message))
                                .setContentIntent(intent).setAutoCancel(true).build()
                            manager.notify(id, notification)
                        }
                        if (newest > previous) prefs.edit().putInt("last_notification_$code", newest).apply()
                    }
                }
            } catch (_: Exception) {
                // A failed periodic poll is retried at the next scheduled interval.
            } finally { jobFinished(params, false) }
        }
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean = true
}
