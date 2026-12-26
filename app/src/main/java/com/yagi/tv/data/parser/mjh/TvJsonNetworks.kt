package com.yagi.tv.data.parser.mjh

import com.yagi.tv.data.parser.obj
import com.yagi.tv.data.parser.str
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject

/**
 * The Perth M3U drops every streaming-only channel into one "Au" group. The tv.json published
 * beside it names the network each channel comes from, which is what the groups should say
 * instead: 7plus, 9Now, 10 Play, SBS, ABC, Sky Racing.
 */
object TvJsonNetworks {

    private val json = Json { ignoreUnknownKeys = true; isLenient = true }

    private val GENERIC_GROUPS = setOf("au", "aus", "australia")

    /** Where channels in a catch-all group go when the index has no network for them (BBC News, Bloomberg). */
    const val FALLBACK_GROUP = "World"

    /** epg_id -> network name, from the companion tv.json. Empty when the text is not that shape. */
    fun parse(text: String): Map<String, String> {
        val root = runCatching { json.parseToJsonElement(text) }.getOrNull() as? JsonObject ?: return emptyMap()
        val out = HashMap<String, String>(root.size)
        for ((_, element) in root) {
            val channel = element as? JsonObject ?: continue
            val id = channel.str("epg_id") ?: channel.str("channel_id") ?: continue
            val network = channel.str("network") ?: continue
            out[id] = network
        }
        return out
    }

    /** Group label for a network name, or null when there is nothing to rename. */
    fun groupFor(network: String?): String? = when (network?.trim()?.lowercase()) {
        null, "" -> null
        "seven" -> "7plus"
        "nine" -> "9Now"
        "ten" -> "10 Play"
        "sky" -> "Sky Racing"
        else -> network.trim()
    }

    /**
     * Group to show for one entry: null to leave the playlist's own group alone. The rewrite only
     * happens when the index actually loaded, so a failed fetch leaves every channel where the M3U
     * put it rather than dumping them all in the fallback.
     */
    fun groupFor(groupTitle: String?, channelId: String?, networks: Map<String, String>): String? {
        if (!isGenericGroup(groupTitle) || networks.isEmpty()) return null
        return groupFor(networks[channelId]) ?: FALLBACK_GROUP
    }

    /** True for the catch-all group the M3U uses where a real network name belongs. */
    fun isGenericGroup(groupTitle: String?): Boolean =
        groupTitle?.trim()?.lowercase() in GENERIC_GROUPS

    /**
     * tv.json sat beside the playlist: https://i.mjh.nz/au/Perth/raw-tv.m3u8 -> .../tv.json.
     * Null for any other host.
     */
    fun siblingUrl(m3uUrl: String): String? {
        val trimmed = m3uUrl.trim()
        if (!trimmed.startsWith("http", ignoreCase = true)) return null
        val bare = trimmed.substringBefore('?')
        if (!bare.contains("i.mjh.nz/")) return null
        val dir = bare.substringBeforeLast('/', missingDelimiterValue = "")
        return if (dir.isBlank()) null else "$dir/tv.json"
    }
}
