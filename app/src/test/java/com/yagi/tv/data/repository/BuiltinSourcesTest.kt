package com.yagi.tv.data.repository

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class BuiltinSourcesTest {

    @Test
    fun `region follows the TV's time zone when none has been picked`() {
        assertEquals("Perth", BuiltinSources.regionForTimeZone("Australia/Perth"))
        assertEquals("Adelaide", BuiltinSources.regionForTimeZone("Australia/Adelaide"))
        assertEquals("Darwin", BuiltinSources.regionForTimeZone("Australia/Darwin"))
        assertEquals("Brisbane", BuiltinSources.regionForTimeZone("Australia/Brisbane"))
        assertEquals("Hobart", BuiltinSources.regionForTimeZone("Australia/Hobart"))
        assertEquals("Melbourne", BuiltinSources.regionForTimeZone("Australia/Melbourne"))
        assertEquals("Sydney", BuiltinSources.regionForTimeZone("Australia/Sydney"))
        assertEquals("Sydney", BuiltinSources.regionForTimeZone("Australia/Canberra"))
        assertEquals("Perth", BuiltinSources.regionForTimeZone("Europe/London"))
        assertEquals("Perth", BuiltinSources.regionForTimeZone(""))
    }

    @Test
    fun `the chosen region and packs decide the built-in lists`() {
        val def = BuiltinSources.sourcesFor("Perth", emptySet())
        assertEquals(2, def.size)
        assertTrue(def[0].url.endsWith("/au-perth.m3u8"))
        assertTrue(def[0].url.contains("yagi/mirror/"))
        assertTrue(def[1].url.endsWith("/plex.m3u"))

        val sydney = BuiltinSources.sourcesFor("sydney", setOf("pluto-us"))
        assertEquals(3, sydney.size)
        assertTrue(sydney[0].url.endsWith("/au-sydney.m3u8"))
        assertTrue(sydney[2].url.endsWith("/pluto-us.m3u"))

        // Unknown region falls back to Perth rather than a 404 list.
        assertTrue(BuiltinSources.sourcesFor("Atlantis", emptySet())[0].url.endsWith("/au-perth.m3u8"))
    }

    @Test
    fun `every source any setting can pick is known, so switching can remove it`() {
        val every = BuiltinSources.sourcesFor("Perth", BuiltinSources.PACKS.map { it.id }.toSet()) +
            BuiltinSources.REGIONS.flatMap { BuiltinSources.sourcesFor(it, emptySet()) }
        for (s in every) {
            assertTrue(s.url, s.url in BuiltinSources.allUrls)
        }
    }
}
