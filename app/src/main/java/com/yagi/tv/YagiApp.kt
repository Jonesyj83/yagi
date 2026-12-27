package com.yagi.tv

import android.app.Application
import com.yagi.tv.data.db.YagiDatabase
import com.yagi.tv.data.repository.BackgroundRefresh
import com.yagi.tv.data.repository.ChannelRepository
import com.yagi.tv.data.repository.EpgRepository
import com.yagi.tv.data.repository.PlaylistRepository
import com.yagi.tv.data.repository.StalkerClientCache
import com.yagi.tv.data.repository.createHttpClient
import com.yagi.tv.data.settings.SettingsRepository
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch

class YagiApp : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        registerActivityLifecycleCallbacks(container.foreground)
        com.yagi.tv.schedule.Notifications.ensureChannels(this)
        // Alarms are lost on force-stop; put back anything still pending.
        container.settings.prime(container.appScope)
        // The channel lists the app come with, so first launch needs no setup at all. After an
        // update they are re-imported once, so changes to how channels are grouped take effect
        // straight away instead of waiting out the refresh interval.
        val prefs = getSharedPreferences("yagi", MODE_PRIVATE)
        val version = com.yagi.tv.BuildConfig.VERSION_NAME
        container.appScope.launch {
            val current = container.settings.get()
            val packs = current.packs
            val region = if (current.regionChosen) current.region else {
                val guessed = com.yagi.tv.data.repository.BuiltinSources.regionForTimeZone(java.util.TimeZone.getDefault().id)
                if (guessed != current.region) runCatching { container.settings.setRegion(guessed) }
                guessed
            }
            com.yagi.tv.data.repository.BuiltinSources.sync(container.playlists, region, packs)
            if (prefs.getString("imported_version", null) != version) {
                container.playlists.markBuiltinStale()
                prefs.edit().putString("imported_version", version).apply()
            }
            container.playlists.getPlaylists()
                .filter { it.lastUpdated == 0L }
                .forEach { container.playlists.refresh(it.id) }
            container.playlists.applyLanguageFilter(current.englishOnly)
            container.backgroundRefresh.refreshStale()
        }
        container.appScope.launch {
            container.recordings.restore()
            container.reminders.restore()
        }
        // A timeshift buffer left behind by a run that was killed is no use to anyone now.
        container.appScope.launch(kotlinx.coroutines.Dispatchers.IO) {
            com.yagi.tv.player.timeshift.TimeshiftFiles.sweep(com.yagi.tv.player.timeshift.TimeshiftStorage.dir(this@YagiApp))
        }
        // Follows the guide refresh interval setting, including later changes to it.
        container.appScope.launch {
            container.settings.settings.map { it.guideRefreshHours }.distinctUntilChanged().collect {
                com.yagi.tv.data.repository.RefreshWorker.schedule(this@YagiApp, it)
            }
        }
    }
}

/** Whether any of our screens is visible, so a reminder may open its popup directly. */
class ForegroundTracker : Application.ActivityLifecycleCallbacks {
    @Volatile private var started = 0
    val visible get() = started > 0
    override fun onActivityStarted(activity: android.app.Activity) { started++ }
    override fun onActivityStopped(activity: android.app.Activity) { started = (started - 1).coerceAtLeast(0) }
    override fun onActivityCreated(activity: android.app.Activity, savedInstanceState: android.os.Bundle?) = Unit
    override fun onActivityResumed(activity: android.app.Activity) = Unit
    override fun onActivityPaused(activity: android.app.Activity) = Unit
    override fun onActivitySaveInstanceState(activity: android.app.Activity, outState: android.os.Bundle) = Unit
    override fun onActivityDestroyed(activity: android.app.Activity) = Unit
}

/** Hand-rolled dependency graph; small enough that a DI framework isn't worth it. */
class AppContainer(app: Application) {
    /** For work that should outlive a screen, like a playlist refresh started from the wizard. */
    val appScope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    val parental = com.yagi.tv.data.parental.ParentalRepository(app)
    val settings = SettingsRepository(app)
    val database = YagiDatabase.create(app)
    val http = createHttpClient()
    private val stalkerClients = StalkerClientCache(http)

    val playlists = PlaylistRepository(app, database, http, stalkerClients) { parental.configured }
    val vod = com.yagi.tv.data.repository.VodRepository(database, http, stalkerClients)
    val channels = ChannelRepository(database, stalkerClients, parental)
    val epg = EpgRepository(app, database, http, settings)
    val backgroundRefresh = BackgroundRefresh(playlists, epg, settings)
    val recordings = com.yagi.tv.data.recording.RecordingRepository(app, database, settings)
    val reminders = com.yagi.tv.reminders.ReminderRepository(app, database, settings)
    val foreground = ForegroundTracker()
    val playback = com.yagi.tv.player.Playback(app, http)
    val sleep = com.yagi.tv.player.SleepSchedule(playback)
    val lastChannel = com.yagi.tv.data.settings.LastChannelStore(app)
    val timeshift = com.yagi.tv.player.timeshift.TimeshiftSessions(app, settings, channels)
}

val android.content.Context.appContainer: AppContainer
    get() = (applicationContext as YagiApp).container
