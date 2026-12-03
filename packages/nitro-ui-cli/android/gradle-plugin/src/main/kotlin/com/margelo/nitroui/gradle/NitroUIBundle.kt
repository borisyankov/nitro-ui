package com.margelo.nitroui.gradle

import org.gradle.api.file.DirectoryProperty
import org.gradle.api.file.RegularFileProperty
import org.gradle.api.tasks.Exec
import org.gradle.api.tasks.Optional
import org.gradle.api.tasks.OutputDirectory
import org.gradle.api.tasks.OutputFile

abstract class NitroUIBundle : Exec() {
  @get:OutputDirectory abstract val outputDirectory: DirectoryProperty
  @get:OutputDirectory abstract val imageDirectory: DirectoryProperty
  @get:Optional @get:OutputFile abstract val frameworkSource: RegularFileProperty
  @get:OutputFile abstract val dependencyFile: RegularFileProperty
}
