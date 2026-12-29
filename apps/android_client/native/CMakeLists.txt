cmake_minimum_required(VERSION 3.22)
project(lac_worker LANGUAGES CXX)
if(NOT ANDROID OR NOT ANDROID_ABI STREQUAL "arm64-v8a")
    message(FATAL_ERROR "Android ARM64 only")
endif()

# Resolve only our pinned, previously compiled archives. No network access.
get_filename_component(private "${CMAKE_CURRENT_SOURCE_DIR}/../../../.private" ABSOLUTE)
set(archives "${private}/android-build/ggml/src")
add_library(lac_worker SHARED worker.cpp ../../../nodes/generate.cpp)
target_compile_features(lac_worker PRIVATE cxx_std_17)
target_include_directories(lac_worker PRIVATE
    "${private}/llama.cpp-7b923e60af99239b876f33c192b736623ab573cf/ggml/include"
    "${private}/llama.cpp-7b923e60af99239b876f33c192b736623ab573cf/include")
target_link_libraries(lac_worker PRIVATE
    "-Wl,--start-group" "${private}/android-build/src/libllama.a" "${archives}/libggml.a"
    "${archives}/libggml-cpu.a" "${archives}/ggml-rpc/libggml-rpc.a"
    "${archives}/libggml-base.a" "-Wl,--end-group" dl m)
target_link_options(lac_worker PRIVATE "-Wl,-z,max-page-size=16384" "-Wl,--exclude-libs,ALL")
target_link_options(lac_worker PRIVATE "-Wl,--wrap=bind" "-Wl,--wrap=connect")
