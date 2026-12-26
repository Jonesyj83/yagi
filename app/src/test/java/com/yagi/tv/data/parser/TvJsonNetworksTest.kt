package com.yagi.tv.data.parser

import com.yagi.tv.data.parser.mjh.TvJsonNetworks
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TvJsonNetworksTest {

    private val sample = """
        {
          "mjh-seven-per": {"epg_id":"mjh-seven-per","name":"Seven","network":"Seven","mjh_master":"https://i.mjh.nz/.r/seven-per.m3u8","programs":[[1,"A"]]},
          "mjh-10-adultanimation": {"epg_id":"mjh-10-adultanimation","name":"Adult Animation","network":"Ten","headers":{"user-agent":"x"}},
          "mjh-gem-wa": {"epg_id":"mjh-gem-wa","name":"9Gem","network":"Nine"},
          "mjh-al-jazeera": {"epg_id":"mjh-al-jazeera","name":"Al Jazeera","network":null},
          "odd": {"name":"No id"}
        }
    """.trimIndent()

    @Test
    fun `reads the network of every channel that names one`() {
        val map = TvJsonNetworks.parse(sample)
        assertEquals("Seven", map["mjh-seven-per"])
        assertEquals("Ten", map["mjh-10-adultanimation"])
        assertEquals("Nine", map["mjh-gem-wa"])
        assertEquals(setOf("mjh-seven-per", "mjh-10-adultanimation", "mjh-gem-wa"), map.keys)
    }

    @Test
    fun `junk text is an empty index, not a crash`() {
        assertTrue(TvJsonNetworks.parse("<html>404</html>").isEmpty())
        assertTrue(TvJsonNetworks.parse("").isEmpty())
        assertTrue(TvJsonNetworks.parse("[]").isEmpty())
    }

    @Test
    fun `networks get the names the group list shows`() {
        assertEquals("7plus", TvJsonNetworks.groupFor("Seven"))
        assertEquals("9Now", TvJsonNetworks.groupFor("Nine"))
        assertEquals("10 Play", TvJsonNetworks.groupFor("Ten"))
        assertEquals("Sky Racing", TvJsonNetworks.groupFor("Sky"))
        assertEquals("SBS", TvJsonNetworks.groupFor("SBS"))
        assertEquals("ABC", TvJsonNetworks.groupFor("ABC"))
        assertNull(TvJsonNetworks.groupFor(null))
        assertNull(TvJsonNetworks.groupFor("  "))
    }

    @Test
    fun `only the catch-all groups are rewritten`() {
        assertTrue(TvJsonNetworks.isGenericGroup("Au"))
        assertTrue(TvJsonNetworks.isGenericGroup(" australia "))
        assertFalse(TvJsonNetworks.isGenericGroup("Perth"))
        assertFalse(TvJsonNetworks.isGenericGroup("World"))
        assertFalse(TvJsonNetworks.isGenericGroup("Classics"))
        assertFalse(TvJsonNetworks.isGenericGroup(null))
    }

    @Test
    fun `a catch-all channel the index does not know lands in World, but only with an index`() {
        val networks = mapOf("mjh-gem-wa" to "Nine")
        assertEquals("9Now", TvJsonNetworks.groupFor("Au", "mjh-gem-wa", networks))
        assertEquals("World", TvJsonNetworks.groupFor("Au", "mjh-bloomberg-tv", networks))
        assertEquals("World", TvJsonNetworks.groupFor("Au", null, networks))
        // Nothing loaded: leave every group as the playlist wrote it.
        assertNull(TvJsonNetworks.groupFor("Au", "mjh-bloomberg-tv", emptyMap()))
        // Groups that already mean something are never rewritten.
        assertNull(TvJsonNetworks.groupFor("Perth", "mjh-gem-wa", networks))
        assertNull(TvJsonNetworks.groupFor("Classics", "mjh-gem-wa", networks))
    }

    @Test
    fun `the index sits beside the playlist`() {
        assertEquals(
            "https://i.mjh.nz/au/Perth/tv.json",
            TvJsonNetworks.siblingUrl("https://i.mjh.nz/au/Perth/raw-tv.m3u8"),
        )
        assertEquals(
            "https://i.mjh.nz/au/Perth/tv.json",
            TvJsonNetworks.siblingUrl("https://i.mjh.nz/au/Perth/raw-tv.m3u8?token=1"),
        )
        assertNull(TvJsonNetworks.siblingUrl("https://raw.githubusercontent.com/s-digweed/PlexTV/main/playlists/plex_au.m3u"))
        assertNull(TvJsonNetworks.siblingUrl("/sdcard/playlist.m3u"))
    }
}
