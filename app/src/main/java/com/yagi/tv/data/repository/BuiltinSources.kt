package com.yagi.tv.data.repository

import com.yagi.tv.data.db.PlaylistEntity
import com.yagi.tv.data.db.PlaylistType

/**
 * The channel lists the app ships with. Seeded once on first launch and then kept up to date by the
 * normal refresh, so opening the app is all it takes: no list to add, no account to sign in to.
 */
object BuiltinSources {
    /** The broadcasters' own apps ask for their streams with this agent; the CDNs refuse a plain one. */
    private const val MJH_UA =
        "otg/1.5.1 (AppleTv Apple TV 4; tvOS16.0; appletv.client) libcurl/7.58.0 OpenSSL/1.0.2o zlib/1.2.11 clib/1.8.56"

    data class Source(
        val name: String,
        val url: String,
        val epgUrl: String? = null,
        val userAgent: String? = null,
        val sortOrder: Int = 0,
    )

    private const val MIRROR = "https://raw.githubusercontent.com/Jonesyj83/yagi/mirror"

    val ALL: List<Source> = listOf(
        Source(
            name = "Free-to-air + 7/9/10/SBS/ABC",
            url = "$MIRROR/au.m3u8",
            epgUrl = "$MIRROR/au.xml.gz",
            userAgent = MJH_UA,
            sortOrder = 0,
        ),
        Source(
            name = "Plex Free",
            url = "$MIRROR/plex.m3u",
            epgUrl = "$MIRROR/plex.xml.gz",
            sortOrder = 1,
        ),
    )

    val urls: Set<String> = ALL.map { it.url }.toSet()

    /** Adds any built-in list that is missing. Safe to call on every start. */
    suspend fun ensureSeeded(playlists: PlaylistRepository) {
        val existing = playlists.getPlaylists().map { it.url }.toSet()
        for (s in ALL) {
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
