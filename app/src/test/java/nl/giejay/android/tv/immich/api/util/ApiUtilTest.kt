package nl.giejay.android.tv.immich.api.util

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking
import okhttp3.ResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.mockito.Mockito.mock
import org.mockito.Mockito.times
import org.mockito.Mockito.verify
import org.mockito.Mockito.`when`
import retrofit2.Response

class ApiUtilTest {

    @Test
    fun `403 requiring all recommends least privilege and reads body once`(): Unit = runBlocking {
        val mockBody = mock(ResponseBody::class.java)
        `when`(mockBody.string()).thenReturn("required permission: all")

        val response = Response.error<String>(403, mockBody)

        val result = ApiUtil.executeAPICall(200) { response }

        assertTrue(result.isLeft())
        assertEquals(
            "API key lacks a required permission. Grant only the read permissions needed by this screen.",
            (result as arrow.core.Either.Left).value
        )
        verify(mockBody, times(1)).string()
    }

    @Test
    fun `403 without required permission all body does not throw and reads body once`(): Unit = runBlocking {
        val mockBody = mock(ResponseBody::class.java)
        `when`(mockBody.string()).thenReturn("some other error body")

        val response = Response.error<String>(403, mockBody)

        val result = ApiUtil.executeAPICall(200) { response }

        assertTrue(result.isLeft())
        assertEquals(
            "Invalid status (403) returned by Immich Server: some other error body",
            (result as arrow.core.Either.Left).value
        )
        verify(mockBody, times(1)).string()
    }

    @Test(expected = CancellationException::class)
    fun `cancelled request is not converted to connection error`(): Unit = runBlocking {
        ApiUtil.executeAPICall<String>(200) { throw CancellationException("test cancellation") }
    }

}
