package com.yagi.tv.data.repository

import com.yagi.tv.data.db.PlaylistEntity
import com.yagi.tv.data.db.PlaylistType

/**
 * The channel lists the app ships with. Kept in step with the region and pack choices in
 * Settings: the free-to-air list for the chosen city, Plex, and whichever streaming packs are
 * switched on. Seeded on first launch and kept up to date by the normal refresh, so opening the
 * app is all it takes: no list to add, no account to sign in to.
 */
object BuiltinSources {
    /** The broadcasters' own apps ask for their streams with this agent; the CDNs refuse a plain one. */
    private const val MJH_UA =
        "otg/1.5.1 (AppleTv Apple TV 4; tvOS16.0; appletv.client) libcurl/7.58.0 OpenSSL/1.0.2o zlib/1.2.11 clib/1.8.56"

    private const val MIRROR = "https://raw.githubusercontent.com/Jonesyj83/yagi/mirror"

    /** Capital cities the mirror publishes free-to-air lists for. Perth is the default. */
    val REGIONS: List<String> = listOf("Perth", "Melbourne", "Sydney", "Brisbane", "Adelaide", "Hobart", "Darwin", "Canberra")

    const val DEFAULT_REGION = "Perth"

    /** Groups the mirror uses for channels that are not in English (plus any old-style name). */
    private val FOREIGN_GROUPS: Set<String> = setOf("other languages", "en español", "en espanol", "español", "espanol", "latino")

    fun isForeignGroup(name: String): Boolean {
        val n = name.trim().lowercase()
        return n in FOREIGN_GROUPS || n.contains("español") || n.contains("espanol") || n.contains("other language")
    }

    data class Pack(val id: String, val name: String)

    /** Optional streaming packs, in the order Settings lists them. */
    val PACKS: List<Pack> = listOf(
        Pack("pluto-us", "Pluto TV (US)"),
        Pack("xumo-us", "Xumo (US)"),
        Pack("tubi-us", "Tubi (US)"),
        Pack("rakuten-uk", "Rakuten TV (UK)"),
        Pack("pluto-uk", "Pluto TV (UK)"),
    )

    /** City to start on when the user has not picked one: follow the TV's time zone. */
    fun regionForTimeZone(zoneId: String): String = when (zoneId) {
        "Australia/Perth" -> "Perth"
        "Australia/Adelaide" -> "Adelaide"
        "Australia/Darwin" -> "Darwin"
        "Australia/Brisbane" -> "Brisbane"
        "Australia/Hobart" -> "Hobart"
        "Australia/Melbourne" -> "Melbourne"
        "Australia/Sydney", "Australia/Canberra", "Australia/Lord_Howe" -> "Sydney"
        "Australia/Eucla" -> "Perth"
        "Australia/Broken_Hill" -> "Adelaide"
        else -> DEFAULT_REGION
    }

    data class Source(
        val name: String,
        val url: String,
        val epgUrl: String? = null,
        val userAgent: String? = null,
        val sortOrder: Int = 0,
    )

    /** Every list this app can ever hold, so switching region or packs removes the old ones. */
    val allUrls: Set<String> by lazy {
        val urls = HashSet<String>()
        urls += "$MIRROR/plex.m3u"
        REGIONS.forEach { urls += "$MIRROR/au-${it.lowercase()}.m3u8" }
        PACKS.forEach { urls += "$MIRROR/${it.id}.m3u" }
        urls
    }

    fun sourcesFor(region: String, packs: Set<String>): List<Source> {
        val city = REGIONS.firstOrNull { it.equals(region, ignoreCase = true) } ?: DEFAULT_REGION
        val slug = city.lowercase()
        val list = ArrayList<Source>()
        list += Source(
            name = "Free-to-air ($city) + 7/9/10/SBS/ABC",
            url = "$MIRROR/au-$slug.m3u8",
            epgUrl = "$MIRROR/au-$slug.xml.gz",
            userAgent = MJH_UA,
            sortOrder = 0,
        )
        list += Source(
            name = "Plex Free",
            url = "$MIRROR/plex.m3u",
            epgUrl = "$MIRROR/plex.xml.gz",
            sortOrder = 1,
        )
        PACKS.forEachIndexed { index, pack ->
            if (pack.id in packs) {
                list += Source(
                    name = pack.name,
                    url = "$MIRROR/${pack.id}.m3u",
                    epgUrl = "$MIRROR/${pack.id}.xml.gz",
                    sortOrder = 2 + index,
                )
            }
        }
        return list
    }

    /** Brings the stored playlists in line with the chosen region and packs. Safe on every start. */
    suspend fun sync(playlists: PlaylistRepository, region: String, packs: Set<String>) {
        val wanted = sourcesFor(region, packs)
        val wantedUrls = wanted.map { it.url }.toSet()
        playlists.getPlaylists()
            .filter { it.url in allUrls && it.url !in wantedUrls }
            .forEach { playlists.delete(it.id) }
        val existing = playlists.getPlaylists().map { it.url }.toSet()
        for (s in wanted) {
            if (s.url in existing) continue
            playlists.add(
                PlaylistEntity(
                    name = s.name,
                    type = PlaylistType.M3U,
                    url = s.url,
                    userAgent = s.userAgent,
                    sortOrder = s.sortOrder,
                ),
                s.epgUrl,
            )
        }
    }
}
