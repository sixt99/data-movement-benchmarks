cmake_minimum_required(VERSION 3.16)

set(CMAKE_ASC_RUN_MODE "npu" CACHE STRING "Run mode: npu, sim")
set(CMAKE_ASC_ARCHITECTURES "dav-2201" CACHE STRING "NPU architecture")
set(ASCEND_SOC_VERSION "Ascend910B1" CACHE STRING "SoC version used by the simulator")

if(NOT CMAKE_ASC_RUN_MODE MATCHES "^(npu|sim)$")
    message(FATAL_ERROR "CMAKE_ASC_RUN_MODE must be npu or sim")
endif()

find_package(ASC REQUIRED)
project(mte2_fixpipe_contention LANGUAGES ASC CXX)

add_executable(mte2_fixpipe_contention mte2_fixpipe_contention.asc)

target_compile_options(mte2_fixpipe_contention PRIVATE
    $<$<COMPILE_LANGUAGE:ASC>:--npu-arch=${CMAKE_ASC_ARCHITECTURES}>
    $<$<COMPILE_LANGUAGE:ASC>:-g>
)

if(CMAKE_ASC_RUN_MODE STREQUAL "sim")
    set(_simulator_candidates
        "$ENV{ASCEND_HOME_PATH}/simulator/${ASCEND_SOC_VERSION}/lib"
        "$ENV{ASCEND_HOME_PATH}/tools/simulator/${ASCEND_SOC_VERSION}/lib"
    )
    foreach(_candidate IN LISTS _simulator_candidates)
        if(IS_DIRECTORY "${_candidate}")
            set(_simulator_lib_dir "${_candidate}")
            break()
        endif()
    endforeach()
    if(NOT _simulator_lib_dir)
        message(FATAL_ERROR
            "Simulator libraries for ${ASCEND_SOC_VERSION} were not found under ASCEND_HOME_PATH")
    endif()

    target_link_directories(mte2_fixpipe_contention PRIVATE "${_simulator_lib_dir}")
    target_link_libraries(mte2_fixpipe_contention PRIVATE runtime_camodel npu_drv)
endif()
