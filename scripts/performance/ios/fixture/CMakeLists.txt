cmake_minimum_required(VERSION 3.22)
project(NitroPerf LANGUAGES C CXX OBJCXX Swift)

add_subdirectory("${NITRO_SOURCE_ROOT}/packages/nitro-ui-layout" layout)
add_subdirectory("${NITRO_SOURCE_ROOT}/packages/nitro-ui-layout-yoga" layout-yoga)

add_executable(NitroPerf MACOSX_BUNDLE
  AppDelegate.swift
  SceneDelegate.swift
  LayoutWorkload.mm
  "${THREAD_BENCHMARK_SOURCE}"
)
target_include_directories(NitroPerf PRIVATE "${NITRO_SOURCE_ROOT}/packages/nitro-ui-layout/include")
target_link_libraries(NitroPerf PRIVATE NitroLayoutProvider "-framework UIKit" "-lc++")
set_target_properties(NitroPerf PROPERTIES
  MACOSX_BUNDLE_INFO_PLIST "${CMAKE_CURRENT_SOURCE_DIR}/Info.plist.in"
  RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/app"
  XCODE_ATTRIBUTE_PRODUCT_BUNDLE_IDENTIFIER "com.margelo.nitroui.performance.${NITRO_VARIANT}"
  XCODE_ATTRIBUTE_CLANG_ENABLE_OBJC_ARC YES
  XCODE_ATTRIBUTE_SWIFT_OBJC_BRIDGING_HEADER "${CMAKE_CURRENT_SOURCE_DIR}/LayoutWorkload.h"
  XCODE_ATTRIBUTE_TARGETED_DEVICE_FAMILY "1,2"
  XCODE_ATTRIBUTE_SWIFT_VERSION 5.0
  XCODE_ATTRIBUTE_SWIFT_OPTIMIZATION_LEVEL "-O"
)
