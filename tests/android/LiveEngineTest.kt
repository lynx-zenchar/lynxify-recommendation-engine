package music.grove

import kotlinx.coroutines.runBlocking
import okhttp3.OkHttpClient
import org.junit.Assert.*
import org.junit.Test

class LiveEngineTest {
    @Test fun twoAccounts() = runBlocking {
        val client = OkHttpClient.Builder().addInterceptor {
            val url = it.request().url.newBuilder().host("127.0.0.1").port(requireNotNull(System.getenv("LYNX_FIXTURE_PORT")).toInt()).build()
            it.proceed(it.request().newBuilder().url(url).build())
        }.build()
        val alice = AudioEngine(Account("https://fixture.invalid","alice","pass"),client)
        val bob = AudioEngine(Account("https://fixture.invalid","bob","pass"),client)
        val history = listOf(Entry(Kind.Song,"nd-a","a"))
        val url = TAILSCALE_ENGINE
        val cold = alice.ranked(url, history, true)
        assertEquals(listOf("nd-b","nd-c"), cold)
        val batch = listOf(ListenEvent("nd-b","skip"),ListenEvent("nd-c","replay"))
        assertTrue(alice.sendFeedback(url, batch))
        assertTrue(alice.sendFeedback(url, batch))
        assertEquals(cold.reversed(),alice.ranked(url,history,true))
        assertEquals(cold,bob.ranked(url,history,true))
        assertEquals(cold,alice.ranked(url,history,false))
        assertTrue(alice.resetFeedback(url))
        assertEquals(cold,alice.ranked(url,history,true))
    }
}
