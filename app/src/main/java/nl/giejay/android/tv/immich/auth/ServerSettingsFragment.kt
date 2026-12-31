package nl.giejay.android.tv.immich.auth

import android.app.AlertDialog
import android.os.Bundle
import android.text.InputType
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.core.view.inputmethod.EditorInfoCompat
import androidx.fragment.app.Fragment
import androidx.lifecycle.lifecycleScope
import androidx.navigation.fragment.findNavController
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import nl.giejay.android.tv.immich.R
import nl.giejay.android.tv.immich.api.ServerPolicy
import nl.giejay.android.tv.immich.shared.prefs.PreferenceManager

class ServerSettingsFragment : Fragment() {
    private var warning: AlertDialog? = null

    override fun onCreateView(inflater: LayoutInflater, container: ViewGroup?, state: Bundle?): View {
        val context = requireContext()
        val padding = (32 * resources.displayMetrics.density).toInt()
        val form = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(padding, padding, padding, padding)
        }
        form.addView(TextView(context).apply {
            setText(R.string.enrollment_server_settings)
            textSize = 28f
        })
        form.addView(TextView(context).apply { setText(R.string.enrollment_server_help) })
        val address = EditText(context).apply {
            id = View.generateViewId()
            setSingleLine(true)
            setText(runCatching { PreferenceManager.profiles.enrollmentServer() }.getOrNull())
            hint = getString(R.string.server_url_text)
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI
            imeOptions = EditorInfo.IME_ACTION_DONE or EditorInfoCompat.IME_FLAG_NO_PERSONALIZED_LEARNING
            isSaveEnabled = false
        }
        form.addView(address)
        val save = Button(context).apply { setText(R.string.submit) }
        form.addView(save)
        fun persist(host: String) {
            if (!save.isEnabled) return
            save.isEnabled = false
            viewLifecycleOwner.lifecycleScope.launch {
                val result = withContext(Dispatchers.IO) {
                    runCatching { PreferenceManager.profiles.setEnrollmentServer(host) }
                }
                if (result.isSuccess) {
                    val nav = findNavController()
                    if (nav.currentDestination?.id == R.id.serverSettingsFragment) nav.popBackStack()
                } else {
                    save.isEnabled = true
                    Toast.makeText(context, R.string.private_save_failed, Toast.LENGTH_LONG).show()
                }
            }
        }
        save.setOnClickListener {
            val host = try {
                ServerPolicy.normalizeServer(address.text.toString())
            } catch (_: IllegalArgumentException) {
                address.error = getString(R.string.private_invalid_server)
                address.requestFocus()
                return@setOnClickListener
            }
            if (host.startsWith("http://")) {
                warning = AlertDialog.Builder(context)
                    .setTitle(R.string.private_http_warning_title)
                    .setMessage(R.string.private_http_warning)
                    .setNegativeButton(android.R.string.cancel, null)
                    .setPositiveButton(R.string.continue_text) { _, _ -> persist(host) }
                    .show()
                warning?.getButton(AlertDialog.BUTTON_NEGATIVE)?.requestFocus()
            } else persist(host)
        }
        address.requestFocus()
        return ScrollView(context).apply { isSaveEnabled = false; addView(form) }
    }

    override fun onStop() {
        warning?.dismiss()
        warning = null
        super.onStop()
    }
}
