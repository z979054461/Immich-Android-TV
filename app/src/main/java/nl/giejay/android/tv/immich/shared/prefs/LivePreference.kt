package nl.giejay.android.tv.immich.shared.prefs

import android.content.SharedPreferences
import androidx.lifecycle.MutableLiveData
import io.reactivex.rxjava3.android.schedulers.AndroidSchedulers
import io.reactivex.rxjava3.core.Observable
import io.reactivex.rxjava3.disposables.Disposable
import io.reactivex.rxjava3.observers.DisposableObserver
import io.reactivex.rxjava3.schedulers.Schedulers

// Each SharedPreferences key has one storage type T, erased by the framework's all map.
@Suppress("UNCHECKED_CAST")
internal fun <T> Map<String, *>.storedValue(key: String): T? = get(key) as T?

class LivePreference<T>(
    private val updates: Observable<String>,
    private val preferences: SharedPreferences,
    private val key: String,
    private val defaultValue: T,
    private val ignoreInitialValue: Boolean = false
) : MutableLiveData<T>() {

    private var disposable: Disposable? = null

    private fun currentValue(): T = preferences.all.storedValue<T>(key) ?: defaultValue

    override fun onActive() {
        super.onActive()
        if(!ignoreInitialValue){
            value = currentValue()
        }

        disposable = updates.filter { t -> t == key }
            .subscribeOn(Schedulers.io())
            .observeOn(AndroidSchedulers.mainThread())
            .subscribeWith(object : DisposableObserver<String>() {
                override fun onComplete() {

                }

                override fun onNext(t: String) {
                    postValue(currentValue())
                }

                override fun onError(e: Throwable) {

                }
            })
    }

    override fun onInactive() {
        super.onInactive()
        disposable?.dispose()
    }
}