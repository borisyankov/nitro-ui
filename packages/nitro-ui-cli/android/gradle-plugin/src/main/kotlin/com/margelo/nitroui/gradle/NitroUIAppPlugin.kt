package com.margelo.nitroui.gradle

import com.android.build.api.artifact.SingleArtifact
import com.android.build.api.dsl.ApplicationExtension
import com.android.build.api.variant.ApplicationAndroidComponentsExtension
import com.android.build.api.variant.LibraryAndroidComponentsExtension
import com.google.gson.Gson
import java.io.File
import org.gradle.api.JavaVersion
import org.gradle.api.Plugin
import org.gradle.api.Project
import org.gradle.api.file.FileTreeElement
import org.gradle.api.specs.Spec
import org.jetbrains.kotlin.gradle.dsl.KotlinAndroidProjectExtension

class NitroUIAppPlugin : Plugin<Project> {
  override fun apply(project: Project) {
    project.pluginManager.withPlugin("com.android.application") {
      configureApp(project)
    }
    project.pluginManager.withPlugin("com.android.library") {
      configureRuntime(project)
    }
  }

  private fun configDirectory(project: Project): File {
    val configuredPath = project.extensions.extraProperties.get("nitroUIConfigDirectory")
    val configPath = requireNotNull(configuredPath)
    return project.file(configPath)
  }

  private fun configureApp(project: Project) {
    val configDirectory = configDirectory(project)
    val abiProperty = project.providers.gradleProperty("nitroUIAbis")
    val abiList = abiProperty.getOrElse("arm64-v8a,x86_64")
    val abis = abiList.split(',')
    val android = project.extensions.getByType(ApplicationExtension::class.java)
    android.defaultConfig.ndk.abiFilters.addAll(abis)
    val sharedLibraries = listOf("**/libc++_shared.so", "**/libfbjni.so")
    android.packaging.jniLibs.pickFirsts.addAll(sharedLibraries)
    android.androidResources.noCompress.add("main.js")
    android.compileOptions.sourceCompatibility = JavaVersion.VERSION_17
    android.compileOptions.targetCompatibility = JavaVersion.VERSION_17
    val kotlin = project.extensions.getByType(KotlinAndroidProjectExtension::class.java)
    kotlin.jvmToolchain(17)
    val components = project.extensions.getByType(ApplicationAndroidComponentsExtension::class.java)
    val selector = components.selector()
    val variants = selector.all()
    components.onVariants(variants) { variant ->
      val capitalized = variant.name.replaceFirstChar { it.uppercase() }
      val apkDirectory = variant.artifacts.get(SingleArtifact.APK)
      val artifactLoader = variant.artifacts.getBuiltArtifactsLoader()
      val metadataFile = File(configDirectory, "apks/${variant.name}.json")
      project.tasks.register("record${capitalized}NitroUIApk", NitroUIApk::class.java) { task ->
        task.dependsOn("assemble${capitalized}")
        task.inputDirectory.set(apkDirectory)
        task.loader.set(artifactLoader)
        task.outputFile.set(metadataFile)
      }
    }
  }

  private fun configureRuntime(project: Project) {
    val configDirectory = configDirectory(project)
    val configurationFile = File(configDirectory, "packages.json")
    val reader = configurationFile.reader()
    val gson = Gson()
    val config = reader.use { gson.fromJson(it, AppConfiguration::class.java) }
    val applicationRoot = project.file(config.projectRoot)
    val components = project.extensions.getByType(LibraryAndroidComponentsExtension::class.java)
    val cliFile = File(config.cliDirectory, "src/cli.ts")
    val sourceDirectories = config.packages.values.toMutableList()
    sourceDirectories.add(config.cliDirectory)
    sourceDirectories.add(config.bundlerDirectory)
    for (module in config.modules) sourceDirectories.add(module.directory)
    val ancestors = generateSequence(applicationRoot) { it.parentFile }
    val candidateLocks = ancestors.map { File(it, "bun.lock") }
    val lockfiles = candidateLocks.filter { it.isFile }
    val fontSource = Spec<FileTreeElement> { entry ->
      val extension = entry.file.extension.lowercase()
      extension == "ttf" || extension == "otf"
    }

    components.onVariants { variant ->
      val capitalized = variant.name.replaceFirstChar { it.uppercase() }
      val production = variant.debuggable == false
      val assetsDirectory = project.layout.buildDirectory.dir("generated/nitroUI/assets/${variant.name}")
      val imagesDirectory = project.layout.buildDirectory.dir("generated/nitroUI/images/${variant.name}")
      val resourcesDirectory = project.layout.buildDirectory.dir("generated/nitroUI/res/${variant.name}")
      val frameworkSource = project.layout.buildDirectory.file("generated/nitroUI/framework/${variant.name}/NitroUIFramework.c")
      val dependencyFile = project.layout.buildDirectory.file("generated/nitroUI/dependencies/${variant.name}.txt")
      val bundle = project.tasks.register("bundle${capitalized}JavaScript", NitroUIBundle::class.java) { task ->
        task.outputDirectory.set(assetsDirectory)
        task.imageDirectory.set(imagesDirectory)
        task.dependencyFile.set(dependencyFile)
        if (production) {
          task.frameworkSource.set(frameworkSource)
          task.inputs.files(File(config.hermescPath), File(config.shermesPath))
        }
        task.workingDir(applicationRoot)
        task.executable(config.bun)
        for (lockfile in lockfiles) {
          task.inputs.file(lockfile)
          val patches = File(lockfile.parentFile, "patches")
          val patchFiles = project.fileTree(patches)
          task.inputs.files(patchFiles)
        }
        task.inputs.property("production", production)
        task.inputs.property("bun", config.bun)
        task.inputs.property("applicationRoot", applicationRoot.absolutePath)
        val appSources = project.fileTree(applicationRoot) { tree ->
          tree.include("**/*.ts", "**/*.tsx", "**/*.js", "**/*.cjs", "**/*.mjs", "**/*.json", "**/*.css", "**/*.svg", "**/*.png", "**/*.jpg", "**/*.jpeg")
          tree.include(fontSource)
          tree.exclude("node_modules/**", ".nitro/**", "android/**", "ios/**", ".git/**")
        }
        task.inputs.files(appSources)
        for (directory in sourceDirectories) {
          val sources = project.fileTree(directory) { tree ->
            tree.include("src/**", "Generated/*.ts", "nitrogen/generated/shared/javascript/**", "package.json")
            tree.include(fontSource)
          }
          task.inputs.files(sources)
        }
        // The files the last bundle was built from, including sources outside
        // the app's directory that the trees above miss, such as a monorepo's
        // shared packages. A new import edits a file already listed here.
        val bundledSources = project.provider {
          val file = dependencyFile.get().asFile
          if (file.isFile) file.readLines().filter { it.isNotEmpty() }.map { File(it) } else emptyList()
        }
        task.inputs.files(bundledSources)
        task.doFirst {
          val assets = task.outputDirectory.get().asFile
          val images = task.imageDirectory.get().asFile
          val destination = File(assets, "main.js")
          val arguments = mutableListOf(
            cliFile.absolutePath, "bundle", "--root", applicationRoot.absolutePath,
            "--output", destination.absolutePath, "--android-assets-dir", images.absolutePath, "--platform", "android",
            "--dependency-file", task.dependencyFile.get().asFile.absolutePath,
          )
          if (production) {
            val framework = task.frameworkSource.get().asFile
            arguments.add("--release")
            arguments.add("--static-framework-output")
            arguments.add(framework.absolutePath)
          }
          task.setArgs(arguments)
        }
      }
      if (production) {
        val nativeBuild = checkNotNull(variant.externalNativeBuild)
        val frameworkArgument = frameworkSource.map { "-DNITRO_UI_FRAMEWORK_SOURCE=${it.asFile.absolutePath}" }
        nativeBuild.arguments.add(frameworkArgument)
        variant.lifecycleTasks.registerPreBuild(bundle)
      }
      val assets = checkNotNull(variant.sources.assets) { "NitroUI requires Android assets." }
      assets.addGeneratedSourceDirectory(bundle) { it.outputDirectory }
      val imageInput = bundle.flatMap { it.imageDirectory }
      val images = project.tasks.register("generate${capitalized}NitroUIImages", NitroUIImages::class.java) { task ->
        task.inputDirectory.set(imageInput)
        task.outputDirectory.set(resourcesDirectory)
      }
      val resources = checkNotNull(variant.sources.res) { "NitroUI requires Android resources." }
      resources.addGeneratedSourceDirectory(images) { it.outputDirectory }
    }
  }
}

private data class AppConfiguration(
  val projectRoot: String,
  val cliDirectory: String,
  val bundlerDirectory: String,
  val bun: String,
  val hermescPath: String,
  val shermesPath: String,
  val packages: Map<String, String>,
  val modules: List<AppModule>,
)

private data class AppModule(val directory: String)
