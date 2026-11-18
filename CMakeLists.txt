cmake_minimum_required(VERSION 3.16)
project(polysurface LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(POLYSURFACE_COMPILE_FLAGS -O3 -fno-math-errno -fno-trapping-math -Wall -Wextra -Wpedantic)
if(APPLE AND CMAKE_SYSTEM_PROCESSOR MATCHES "arm64")
    list(APPEND POLYSURFACE_COMPILE_FLAGS -mcpu=apple-m1)
elseif(NOT APPLE)
    list(APPEND POLYSURFACE_COMPILE_FLAGS -march=native)
endif()

add_library(polysurface_core SHARED
    cpp/src/lob_engine.cpp
    cpp/src/svi_surface.cpp
    cpp/src/frank_wolfe_arb.cpp
    cpp/src/c_api.cpp
)
target_include_directories(polysurface_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/cpp/include)
target_compile_options(polysurface_core PRIVATE ${POLYSURFACE_COMPILE_FLAGS})
find_package(Threads REQUIRED)
target_link_libraries(polysurface_core PRIVATE Threads::Threads)

add_executable(polysurface_bench
    cpp/src/bench_main.cpp
)
target_include_directories(polysurface_bench PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/cpp/include)
target_compile_options(polysurface_bench PRIVATE ${POLYSURFACE_COMPILE_FLAGS})
target_link_libraries(polysurface_bench PRIVATE polysurface_core Threads::Threads)

if(CMAKE_BUILD_TYPE STREQUAL "Release")
    include(CheckIPOSupported)
    check_ipo_supported(RESULT ipo_supported OUTPUT ipo_error)
    if(ipo_supported)
        set_property(TARGET polysurface_core PROPERTY INTERPROCEDURAL_OPTIMIZATION TRUE)
        set_property(TARGET polysurface_bench PROPERTY INTERPROCEDURAL_OPTIMIZATION TRUE)
    endif()
endif()
