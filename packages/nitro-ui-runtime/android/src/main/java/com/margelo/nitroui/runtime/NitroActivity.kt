package com.margelo.nitroui.runtime

import android.content.ComponentCallbacks2
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.ViewGroup
import android.view.ViewTreeObserver
import android.window.SplashScreenView
import androidx.activity.enableEdgeToEdge
import androidx.annotation.RequiresApi
import androidx.appcompat.app.AppCompatActivity
import androidx.core.splashscreen.SplashScreen.Companion.installSplashScreen
import androidx.core.view.doOnLayout
import androidx.fragment.app.FragmentContainerView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.ViewModelProvider
import com.margelo.nitro.renderer.AndroidHost
import com.margelo.nitro.renderer.HybridApplication

/** Hosts a JS application whose runtime survives Activity recreation. */
open class NitroActivity : AppCompatActivity() {
  internal lateinit var session: NitroSession
  protected open val bundleAsset = "main.js"
  private var splashLayoutListener: ViewTreeObserver.OnGlobalLayoutListener? = null
  private val reloadOnStart = LifecycleEventObserver { _, event ->
    if (event == Lifecycle.Event.ON_START) reload()
  }

  override fun onCreate(savedInstanceState: Bundle?) {
    val splashScreen = installSplashScreen()
    // The retained JS session owns controllers and rebuilds their Fragment hosts.
    // After process death there is no runtime, so JS reconstructs the application.
    super.onCreate(null)
    enableEdgeToEdge()
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
      splashScreen.setOnExitAnimationListener { splashView ->
        stopWatchingSplashTransfer()
        splashView.remove()
      }
    }
    for (initializer in activityInitializers) initializer.onCreate(this)
    // Library loads are serialized, so this starts after the initializers have loaded theirs.
    RuntimeLibrary.preload()
    session = ViewModelProvider(this)[NitroSession::class.java]
    // With no bundle on the way, a Debug build shows the dev launcher or an error, and the splash screen would cover it.
    splashScreen.setKeepOnScreenCondition {
      val window = session.window
      val keep =
        if (window == null) BuildConfig.DEBUG == false || DevServerStart.isLoading
        else window.shouldKeepSplashScreen()
      if (keep == false && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) watchSplashTransfer()
      keep
    }
    val container = FragmentContainerView(this)
    container.id = View.generateViewId()
    setContentView(container)
    container.doOnLayout {
      AndroidHost.attach(this, ::reload)
      val window = session.window
      if (window == null) start()
      else {
        window.makeKeyAndVisible()
        session.runtime?.setActive(true)
      }
    }
  }

  @RequiresApi(Build.VERSION_CODES.S)
  private fun watchSplashTransfer() {
    val decor = window.decorView as ViewGroup
    val listener = ViewTreeObserver.OnGlobalLayoutListener {
      // Android adds its copy to the decor and draws it before dispatching the exit callback.
      for (index in 0 until decor.childCount) {
        val child = decor.getChildAt(index)
        if (child is SplashScreenView) {
          child.alpha = 0f
          stopWatchingSplashTransfer()
          break
        }
      }
    }
    splashLayoutListener = listener
    decor.viewTreeObserver.addOnGlobalLayoutListener(listener)
    listener.onGlobalLayout()
  }

  private fun stopWatchingSplashTransfer() {
    val listener = splashLayoutListener ?: return
    window.decorView.viewTreeObserver.removeOnGlobalLayoutListener(listener)
    splashLayoutListener = null
  }

  override fun onStop() {
    stopWatchingSplashTransfer()
    super.onStop()
  }

  private fun start() {
    if (BuildConfig.DEBUG) DevServerStart.start(this) else startBundled()
  }

  private fun startBundled() {
    session.close()
    val runtime = JSRuntime(this)
    session.runtime = runtime
    runtime.evaluateAsset(applicationContext.assets, bundleAsset)
    val window = HybridApplication.createWindow()
    session.window = window
    window.makeKeyAndVisible()
  }

  private fun reload() {
    // Fragments can't change once the Activity has saved its state, so a reload in the background waits for its next start.
    if (supportFragmentManager.isStateSaved) {
      lifecycle.addObserver(reloadOnStart)
      return
    }
    lifecycle.removeObserver(reloadOnStart)
    session.runtime?.setActive(false)
    for (fragment in supportFragmentManager.fragments) {
      val transaction = supportFragmentManager.beginTransaction()
      transaction.remove(fragment)
      transaction.commitNow()
    }
    // Starting closes the old runtime, after a Debug app has started downloading its next scripts.
    start()
  }

  override fun onDestroy() {
    session.runtime?.setActive(false)
    super.onDestroy()
    AndroidHost.detach(this, isChangingConfigurations)
  }

  override fun onTrimMemory(level: Int) {
    super.onTrimMemory(level)
    if (level >= ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW)
      session.runtime?.handleMemoryPressure()
  }

  override fun onLowMemory() {
    super.onLowMemory()
    session.runtime?.handleMemoryPressure()
  }
}
