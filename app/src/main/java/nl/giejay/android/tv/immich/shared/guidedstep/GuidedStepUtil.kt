package nl.giejay.android.tv.immich.shared.guidedstep

import androidx.leanback.widget.GuidedAction
import nl.giejay.android.tv.immich.ImmichApplication

object GuidedStepUtil {
    private fun builder() = GuidedAction.Builder(checkNotNull(ImmichApplication.appContext))

    fun addAction(actions: MutableList<GuidedAction>, id: Long, title: String, desc: String) {
        actions.add(
            builder()
                .id(id)
                .title(title)
                .description(desc)
                .build()
        )
    }

    fun addEditableAction(
        actions: MutableList<GuidedAction>,
        id: Long,
        title: String,
        desc: String?,
        inputType: Int
    ) {
        actions.add(
            builder()
                .id(id)
                .title(title)
                .descriptionEditable(true)
                .descriptionInputType(inputType)
                .description(desc)
                .build()
        )
    }

    fun addCheckedAction(
        actions: MutableList<GuidedAction>, id: Long, title: String, desc: String,
        checked: Boolean, checkSetId: Int = -1
    ) {
        val guidedAction: GuidedAction = builder()
            .title(title)
            .description(desc)
            .id(id)
            .checkSetId(checkSetId)
            .build()
        guidedAction.isChecked = checked
        actions.add(guidedAction)
    }
}