cmake_minimum_required(VERSION 3.19)

set(ICS_NATIVEAOT_USER_SDK "" CACHE PATH "Path to ICS SDK root directory")
if(NOT ICS_NATIVEAOT_USER_SDK)
    message(FATAL_ERROR "Please set ICS_NATIVEAOT_USER_SDK, e.g. -DICS_NATIVEAOT_USER_SDK=/path/to/sdk")
endif()

set(ICS_NATIVEAOT_USER_PROJECT_DIR "" CACHE PATH "Path to the user project directory")

set(ICS_BOARD_SUPPORT_PACKAGE "" CACHE PATH "Path to ICS board sdk directory")
if(NOT ICS_BOARD_SUPPORT_PACKAGE)
    message(FATAL_ERROR "Please set ICS_BOARD_SUPPORT_PACKAGE, e.g. -DICS_BOARD_SUPPORT_PACKAGE=/path/to/board/sdk")
endif()

file(TO_CMAKE_PATH "${ICS_NATIVEAOT_USER_SDK}" ICS_NATIVEAOT_USER_SDK)
file(TO_CMAKE_PATH "${ICS_BOARD_SUPPORT_PACKAGE}" ICS_BOARD_SUPPORT_PACKAGE)
if(ICS_NATIVEAOT_USER_PROJECT_DIR)
    file(TO_CMAKE_PATH "${ICS_NATIVEAOT_USER_PROJECT_DIR}" ICS_NATIVEAOT_USER_PROJECT_DIR)
endif()
set(ICS_NATIVEAOT_USER_LIBS "${ICS_BOARD_SUPPORT_PACKAGE}/libs")
set(ICS_NATIVEAOT_USER_LINKER_DIR "${ICS_BOARD_SUPPORT_PACKAGE}/linker")

set(ICS_NATIVEAOT_USER_TOOLCHAIN_DIR "" CACHE PATH "Optional explicit directory containing arm-none-eabi-gcc")

if(CMAKE_HOST_WIN32)
    set(ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX ".exe")
else()
    set(ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX "")
endif()

set(_ics_gcc_search_hints)
if(ICS_NATIVEAOT_USER_TOOLCHAIN_DIR)
    file(TO_CMAKE_PATH "${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}" ICS_NATIVEAOT_USER_TOOLCHAIN_DIR)
    list(APPEND _ics_gcc_search_hints "${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}")
endif()
if(EXISTS "${ICS_NATIVEAOT_USER_SDK}/toolchains/arm-none-eabi/13.3.1-xpack-1.1/bin")
    list(APPEND _ics_gcc_search_hints "${ICS_NATIVEAOT_USER_SDK}/toolchains/arm-none-eabi/13.3.1-xpack-1.1/bin")
endif()

find_program(ICS_NATIVEAOT_USER_GCC
    NAMES arm-none-eabi-gcc${ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX}
    HINTS ${_ics_gcc_search_hints}
    DOC "ARM GNU C compiler")
if(NOT ICS_NATIVEAOT_USER_GCC)
    message(FATAL_ERROR
        "Could not find arm-none-eabi-gcc${ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX}. "
        "Configure IcsArmToolchainBin, set ICS_NATIVEAOT_USER_TOOLCHAIN_DIR, or add arm-none-eabi-gcc to PATH.")
endif()
get_filename_component(ICS_NATIVEAOT_USER_TOOLCHAIN_DIR "${ICS_NATIVEAOT_USER_GCC}" DIRECTORY)
message(STATUS "ICS NativeAOT user toolchain: ${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}")
message(STATUS "ICS board sdk: ${ICS_BOARD_SUPPORT_PACKAGE}")

set(CMAKE_SYSTEM_NAME Generic CACHE STRING "Target system name" FORCE)
set(CMAKE_SYSTEM_PROCESSOR arm CACHE STRING "Target system processor" FORCE)
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY CACHE STRING "Avoid executable link checks for cross-compiling" FORCE)
set(CMAKE_C_COMPILER "${ICS_NATIVEAOT_USER_GCC}" CACHE FILEPATH "ARM GNU C compiler" FORCE)
set(CMAKE_CXX_COMPILER "${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}/arm-none-eabi-g++${ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX}" CACHE FILEPATH "ARM GNU C++ compiler" FORCE)

project(IcsNativeAotUserImage C CXX)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Load board CPU flags and defines strictly from module.icsmod (kind == "runtime-board").
set(_ics_board_manifest "${ICS_BOARD_SUPPORT_PACKAGE}/module.icsmod")
if(NOT EXISTS "${_ics_board_manifest}")
    message(FATAL_ERROR
        "Board runtime manifest not found: '${_ics_board_manifest}'. "
        "Every ICS NativeAOT board runtime package must provide 'module.icsmod' (kind='runtime-board') with 'runtimeBoard.arch.cpuFlags'.")
endif()

set(ICS_NATIVEAOT_USER_ARCH_FLAGS "")
set(ICS_NATIVEAOT_BOARD_DEFINES "")
file(READ "${_ics_board_manifest}" _ics_board_json)
string(JSON _ics_board_kind ERROR_VARIABLE _ics_board_kind_err GET "${_ics_board_json}" kind)
if(_ics_board_kind_err OR NOT _ics_board_kind STREQUAL "runtime-board")
    message(FATAL_ERROR
        "Invalid board runtime manifest '${_ics_board_manifest}': expected top-level \"kind\": \"runtime-board\", got '${_ics_board_kind}'.")
endif()
string(JSON _ics_cpu_flags_len ERROR_VARIABLE _ics_cpu_flags_err LENGTH "${_ics_board_json}" runtimeBoard arch cpuFlags)
if(NOT _ics_cpu_flags_err AND _ics_cpu_flags_len GREATER 0)
    math(EXPR _ics_cpu_flags_last "${_ics_cpu_flags_len} - 1")
    foreach(_idx RANGE 0 ${_ics_cpu_flags_last})
        string(JSON _flag GET "${_ics_board_json}" runtimeBoard arch cpuFlags ${_idx})
        list(APPEND ICS_NATIVEAOT_USER_ARCH_FLAGS "${_flag}")
    endforeach()
endif()
string(JSON _ics_defines_len ERROR_VARIABLE _ics_defines_err LENGTH "${_ics_board_json}" runtimeBoard arch defines)
if(NOT _ics_defines_err AND _ics_defines_len GREATER 0)
    math(EXPR _ics_defines_last "${_ics_defines_len} - 1")
    foreach(_idx RANGE 0 ${_ics_defines_last})
        string(JSON _def GET "${_ics_board_json}" runtimeBoard arch defines ${_idx})
        list(APPEND ICS_NATIVEAOT_BOARD_DEFINES "${_def}")
    endforeach()
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_ics_board_manifest}")

if(NOT ICS_NATIVEAOT_USER_ARCH_FLAGS)
    message(FATAL_ERROR
        "Missing or empty 'runtimeBoard.arch.cpuFlags' in '${_ics_board_manifest}'. "
        "Declare target CPU/FPU/ABI flags (e.g. [\"-mcpu=cortex-m7\", \"-mthumb\", \"-mfpu=fpv5-d16\", \"-mfloat-abi=hard\"]) in module.icsmod.")
endif()

message(STATUS "Board arch flags (module.icsmod): ${ICS_NATIVEAOT_USER_ARCH_FLAGS}")
message(STATUS "Board defines (module.icsmod): ${ICS_NATIVEAOT_BOARD_DEFINES}")

set(ICS_NATIVEAOT_USER_C_COMPILE_FLAGS
    "-O1"
    "-fdata-sections"
    "-ffunction-sections"
    "-fno-asynchronous-unwind-tables"
    "-fno-common"
    "-fno-omit-frame-pointer"
    "-fno-optimize-sibling-calls"
    "-fno-short-enums"
    "-fno-stack-protector"
    "-fno-strict-aliasing"
    "-funwind-tables"
    "-fvisibility=hidden"
    "-g"
)

set(ICS_NATIVEAOT_USER_CXX_COMPILE_FLAGS
    "-O1"
    "-fasynchronous-unwind-tables"
    "-fdata-sections"
    "-ffunction-sections"
    "-fno-common"
    "-fno-exceptions"
    "-fno-omit-frame-pointer"
    "-fno-optimize-sibling-calls"
    "-fno-rtti"
    "-fno-short-enums"
    "-fno-stack-protector"
    "-fno-strict-aliasing"
    "-fno-threadsafe-statics"
    "-funwind-tables"
    "-fvisibility=hidden"
    "-g"
)

set(ICS_NATIVEAOT_USER_DEFINITIONS
    "ARM_FEATURES"
    "BROTLI_HAVE_LOG2=1"
    "ENGINESDIR=/\"/mnt/sd0/openssl/lib/engines-3/\""
    "FEATURE_64BIT_ALIGNMENT"
    "FEATURE_BASICFREEZE"
    "FEATURE_CACHED_INTERFACE_DISPATCH"
    "FEATURE_CONSERVATIVE_GC"
    "FEATURE_CUSTOM_IMPORTS"
    "FEATURE_DYNAMIC_CODE"
    "FEATURE_EMULATED_TLS"
    "FEATURE_HIJACK"
    "FEATURE_JAVAMARSHAL"
    "FEATURE_NATIVEAOT"
    "FEATURE_PERFTRACING"
    "FEATURE_RX_THUNKS"
    "HAVE_ALIGNED_ALLOC"
    "HAVE_ARM_ACLE_H"
    "HAVE_ATTRIBUTE_ALIGNED"
    "HAVE_BUILTIN_ASSUME_ALIGNED"
    "HAVE_BUILTIN_CTZ"
    "HAVE_BUILTIN_CTZLL"
    "HAVE_VISIBILITY_HIDDEN"
    "HAVE_VISIBILITY_INTERNAL"
    "HOST_ARMV7M"
    "INTERFACE_DISPATCH_CACHE_HAS_CELL_BACKPOINTER"
    "LIBCXXABI_BAREMETAL"
    "LIBCXXABI_NON_DEMANGLING_TERMINATE"
    "LIBCXX_BUILDING_LIBCXXABI"
    "MODULESDIR=/\"/mnt/sd0/openssl/lib/ossl-modules/\""
    "NATIVEAOT"
    "NDEBUG"
    "OPENSSLDIR=/\"/mnt/sd0/openssl/\""
    "OPENSSL_BUILDING_OPENSSL"
    "OPENSSL_NO_ENGINE"
    "OPENSSL_RAND_SEED_GETRANDOM"
    "OPENSSL_USE_NODELETE"
    "OS_LINUX"
    "TARGET_ARMV7M"
    "TARGET_ARM_VFP_V5_D16"
    "TARGET_NUTTX"
    "TARGET_UNIX"
    "TINY_ICU"
    "UNIX_ARM_ABI"
    "USE_HAL_DRIVER"
    "USE_PWR_LDO_SUPPLY"
    "VERIFY_HEAP"
    "WITH_GZFILEOP"
    "ZLIB_COMPAT"
    "_DEBUG"
    "_GNU_SOURCE=1"
    "_LIB"
    "_LIBCPP_BUILDING_LIBRARY"
    "_LIBUNWIND_ARM_EHABI"
    "_LIBUNWIND_DISABLE_ZERO_COST_APIS=1"
    "_LIBUNWIND_IS_BAREMETAL"
    "_LIBUNWIND_IS_NATIVE_ONLY"
    "_URC_FATAL_PHASE1_ERROR=_URC_FAILURE"
    "_URC_FATAL_PHASE2_ERROR=_URC_FAILURE"
    "__ARM_ARCH_ISA_THUMB=2"
    "__KERNEL__"
    "__NuttX__"
    "__arm__"
    ${ICS_NATIVEAOT_BOARD_DEFINES}
)

set(ICS_NATIVEAOT_USER_INCLUDE_DIRS
    "${ICS_BOARD_SUPPORT_PACKAGE}/include"
    "${ICS_BOARD_SUPPORT_PACKAGE}/include/apps"
    "${ICS_BOARD_SUPPORT_PACKAGE}/include/nuttx"
    "${ICS_BOARD_SUPPORT_PACKAGE}/include/nuttx/cxx"
    "${ICS_BOARD_SUPPORT_PACKAGE}/include/nuttx_build"
    "${ICS_BOARD_SUPPORT_PACKAGE}/include/nuttx_build/libcxx_config"
)

set(ICS_NATIVEAOT_USER_UNWIND_WRAP_LINK_FLAGS
    "-Wl,--wrap=_Unwind_RaiseException"
    "-Wl,--wrap=_Unwind_Resume"
    "-Wl,--wrap=_Unwind_ForcedUnwind"
    "-Wl,--wrap=_Unwind_Complete"
    "-Wl,--wrap=_Unwind_DeleteException"
    "-Wl,--wrap=_Unwind_GetRegionStart"
    "-Wl,--wrap=_Unwind_GetLanguageSpecificData"
    "-Wl,--wrap=_Unwind_VRS_Get"
    "-Wl,--wrap=_Unwind_VRS_Set"
    "-Wl,--wrap=_Unwind_VRS_Pop"
    "-Wl,--wrap=__gnu_unwind_frame"
    "-Wl,--wrap=__aeabi_unwind_cpp_pr0"
    "-Wl,--wrap=__aeabi_unwind_cpp_pr1"
    "-Wl,--wrap=__aeabi_unwind_cpp_pr2"
)

set(ICS_NATIVEAOT_IMAGE_KIND "Full" CACHE STRING "ICS NativeAOT image kind: Monolithic, Full, FrozenCore, or UserApp")
set_property(CACHE ICS_NATIVEAOT_IMAGE_KIND PROPERTY STRINGS Monolithic Full FrozenCore UserApp)

set(ICS_NATIVEAOT_USER_LIBRARIES
    "${ICS_NATIVEAOT_USER_LIBS}/libBrotli.a"
    "${ICS_NATIVEAOT_USER_LIBS}/libSystem_IO_Compression_Native.a"
    "${ICS_NATIVEAOT_USER_LIBS}/libSystem_Native.a"
    "${ICS_NATIVEAOT_USER_LIBS}/libSystem_Net_Security_Native_Nuttx.a"
    "${ICS_NATIVEAOT_USER_LIBS}/libSystem_Security_Cryptography_Native.a"
    "${ICS_NATIVEAOT_USER_LIBS}/libopenssl.a"
)
foreach(_ics_opt_lib IN ITEMS
        "${ICS_NATIVEAOT_USER_LIBS}/libics_csharp_pinvoke.a"
        "${ICS_NATIVEAOT_USER_LIBS}/libSystem_Globalization_Native_Nuttx.a")
    if(EXISTS "${_ics_opt_lib}")
        list(APPEND ICS_NATIVEAOT_USER_LIBRARIES "${_ics_opt_lib}")
    endif()
endforeach()

set(ICS_NATIVEAOT_USER_LVGL_LIB "${ICS_NATIVEAOT_USER_LIBS}/liblvgl.a")

set(ICS_NATIVEAOT_USER_TARGET_NAME "ics_nativeaot_user.elf" CACHE STRING "ICS NativeAOT user ELF target name")
set(ICS_NATIVEAOT_FROZENCORE_ELF "" CACHE FILEPATH "Matching FrozenCore ELF used for UserApp placement")
set(ICS_NATIVEAOT_FROZENCORE_CONTRACT "" CACHE FILEPATH "FrozenCore contract pruned against the final linked ELF")
set(ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS "" CACHE FILEPATH "ILC-generated FrozenCore published native symbol names")
set(ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD "" CACHE FILEPATH "Matching FrozenCore published symbol address script")
set(ICS_NATIVEAOT_LINKER_ROOTS "" CACHE FILEPATH "ILC-generated exact linker roots for physical ABI assets and hydration targets")
set(ICS_NATIVEAOT_USERAPP_LINKER_SCRIPT "${CMAKE_BINARY_DIR}/ics_userapp.ld" CACHE FILEPATH "UserApp linker script generated from ICS_NATIVEAOT_FROZENCORE_ELF")
set(ICS_NATIVEAOT_LAYOUT "${ICS_BOARD_SUPPORT_PACKAGE}/module.icsmod" CACHE FILEPATH "Board NativeAOT execution layout (module.icsmod)")
set(ICS_NATIVEAOT_EXECUTION_MODE "RAM" CACHE STRING "NativeAOT execution mode: RAM or XIP")
set_property(CACHE ICS_NATIVEAOT_EXECUTION_MODE PROPERTY STRINGS RAM XIP)
set(ICS_NATIVEAOT_BINMAKE_PACKAGE ON CACHE BOOL "Generate PackV13 S19/BIN with the board BinMake tool")
set(ICS_NATIVEAOT_BINMAKE_DIR "${ICS_NATIVEAOT_USER_SDK}/tools/binmake" CACHE PATH "SDK BinMake tool directory")
set(ICS_NATIVEAOT_BINMAKE_TOOL "${ICS_NATIVEAOT_BINMAKE_DIR}/BinMake.exe" CACHE FILEPATH "SDK BinMake executable")
set(ICS_NATIVEAOT_BINMAKE_TEMPLATE "${ICS_NATIVEAOT_BINMAKE_DIR}/binmake_config.csx.in" CACHE FILEPATH "Initial BinMake configuration template")
set(ICS_NATIVEAOT_BINMAKE_CONFIG "${CMAKE_SOURCE_DIR}/binmake_config.csx" CACHE FILEPATH "Editable BinMake configuration")
set(ICS_NATIVEAOT_BINMAKE_KEY "${ICS_NATIVEAOT_BINMAKE_DIR}/Rsa2048Key.brkey" CACHE FILEPATH "BinMake private-key input")

if(NOT EXISTS "${ICS_NATIVEAOT_LAYOUT}")
    message(FATAL_ERROR "Board NativeAOT layout not found: ${ICS_NATIVEAOT_LAYOUT}")
endif()

set(_ics_nativeaot_binmake_enabled FALSE)
if(ICS_NATIVEAOT_BINMAKE_PACKAGE AND
   (ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full" OR
    ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
    ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp"))
    foreach(_ics_binmake_asset IN ITEMS
            "${ICS_NATIVEAOT_BINMAKE_TOOL}"
            "${ICS_NATIVEAOT_BINMAKE_TEMPLATE}"
            "${ICS_NATIVEAOT_BINMAKE_KEY}")
        if(NOT EXISTS "${_ics_binmake_asset}")
            message(FATAL_ERROR "NativeAOT BinMake asset not found: ${_ics_binmake_asset}")
        endif()
    endforeach()
    if(NOT EXISTS "${ICS_NATIVEAOT_BINMAKE_CONFIG}")
        configure_file(
            "${ICS_NATIVEAOT_BINMAKE_TEMPLATE}"
            "${ICS_NATIVEAOT_BINMAKE_CONFIG}"
            @ONLY)
        message(STATUS "Created editable BinMake config: ${ICS_NATIVEAOT_BINMAKE_CONFIG}")
    endif()
    set(_ics_nativeaot_binmake_enabled TRUE)
endif()

# Select linker script based on image kind
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore")
    set(ICS_USER_LINKER_SCRIPT "${CMAKE_BINARY_DIR}/ics_frozencore.ld")
elseif(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    set(ICS_USER_LINKER_SCRIPT "${ICS_NATIVEAOT_USERAPP_LINKER_SCRIPT}")
elseif(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Monolithic")
    set(ICS_USER_LINKER_SCRIPT "${ICS_NATIVEAOT_USER_LINKER_DIR}/ics_monolithic.ld")
elseif(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full")
    set(ICS_USER_LINKER_SCRIPT "${CMAKE_BINARY_DIR}/ics_full.ld")
else()
    message(FATAL_ERROR "Invalid ICS_NATIVEAOT_IMAGE_KIND: ${ICS_NATIVEAOT_IMAGE_KIND}. Expected Monolithic, Full, FrozenCore, or UserApp.")
endif()

if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Monolithic" AND
   NOT EXISTS "${ICS_USER_LINKER_SCRIPT}")
    message(FATAL_ERROR "Linker script for ${ICS_NATIVEAOT_IMAGE_KIND} not found: ${ICS_USER_LINKER_SCRIPT}")
endif()

# UserApp placement comes from the matching ELF; symbol resolution uses only
# the ILC-published FrozenCore ABI address script.
set(ICS_USER_LINK_EXTRA_OPTIONS "")
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    if(NOT ICS_NATIVEAOT_FROZENCORE_ELF)
        message(FATAL_ERROR "ICS_NATIVEAOT_FROZENCORE_ELF is required for UserApp mode")
    endif()
    if(NOT EXISTS "${ICS_NATIVEAOT_FROZENCORE_ELF}")
        message(FATAL_ERROR
            "Matching FrozenCore ELF for UserApp not found: ${ICS_NATIVEAOT_FROZENCORE_ELF}")
    endif()
    if(NOT ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD OR
       NOT EXISTS "${ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD}")
        message(FATAL_ERROR
            "Matching FrozenCore exports LD for UserApp not found: ${ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD}")
    endif()
    if(NOT ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS OR
       NOT EXISTS "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}")
        message(FATAL_ERROR
            "Matching FrozenCore ILC export symbols for UserApp not found: ${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}")
    endif()
endif()
set(ICS_NATIVEAOT_USER_TARGET_BASENAME "${ICS_NATIVEAOT_USER_TARGET_NAME}")
get_filename_component(ICS_NATIVEAOT_USER_TARGET_BASENAME "${ICS_NATIVEAOT_USER_TARGET_BASENAME}" NAME_WE)
set(ICS_NATIVEAOT_USER_MANAGED_DEBUG_INDEX_JSON "" CACHE FILEPATH "Path to managed_debug_index.ilc.json generated by dotnet publish")
set(ICS_NATIVEAOT_USER_LINKED_TOOL_DIR "${ICS_NATIVEAOT_USER_SDK}/tools/nativeaot-link" CACHE PATH "Path to SDK NativeAOT link tools")
set(ICS_NATIVEAOT_USER_LINKED_TOOL_PY "${ICS_NATIVEAOT_USER_LINKED_TOOL_DIR}/managed_debug_link.py")

if(WIN32)
    find_program(ICS_NATIVEAOT_USER_PYTHON_LAUNCHER py)
    if(ICS_NATIVEAOT_USER_PYTHON_LAUNCHER)
        set(ICS_NATIVEAOT_USER_PYTHON_COMMAND "${ICS_NATIVEAOT_USER_PYTHON_LAUNCHER}" "-3")
    else()
        find_program(ICS_NATIVEAOT_USER_PYTHON_EXECUTABLE python)
        set(ICS_NATIVEAOT_USER_PYTHON_COMMAND "${ICS_NATIVEAOT_USER_PYTHON_EXECUTABLE}")
    endif()
else()
    find_program(ICS_NATIVEAOT_USER_PYTHON_EXECUTABLE python3)
    if(NOT ICS_NATIVEAOT_USER_PYTHON_EXECUTABLE)
        find_program(ICS_NATIVEAOT_USER_PYTHON_EXECUTABLE python)
    endif()
    set(ICS_NATIVEAOT_USER_PYTHON_COMMAND "${ICS_NATIVEAOT_USER_PYTHON_EXECUTABLE}")
endif()

set(CMAKE_NM "${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}/arm-none-eabi-nm${ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX}" CACHE FILEPATH "ARM GNU nm" FORCE)
set(CMAKE_OBJCOPY "${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}/arm-none-eabi-objcopy${ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX}" CACHE FILEPATH "ARM GNU objcopy" FORCE)
set(CMAKE_READELF "${ICS_NATIVEAOT_USER_TOOLCHAIN_DIR}/arm-none-eabi-readelf${ICS_NATIVEAOT_USER_TOOLCHAIN_EXE_SUFFIX}" CACHE FILEPATH "ARM GNU readelf" FORCE)

if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    if(NOT ICS_NATIVEAOT_EXECUTION_MODE)
        message(FATAL_ERROR "ICS_NATIVEAOT_EXECUTION_MODE is required for ${ICS_NATIVEAOT_IMAGE_KIND}")
    endif()
    string(TOUPPER "${ICS_NATIVEAOT_EXECUTION_MODE}" ICS_NATIVEAOT_EXECUTION_MODE)
    set(_ics_nativeaot_linker_generator
        "${ICS_NATIVEAOT_USER_LINKED_TOOL_DIR}/gen_nativeaot_link_script.py")
    if(NOT EXISTS "${_ics_nativeaot_linker_generator}")
        message(FATAL_ERROR "NativeAOT linker-script generator is missing: ${_ics_nativeaot_linker_generator}")
    endif()
    set(_ics_nativeaot_layout_args
        --layout "${ICS_NATIVEAOT_LAYOUT}"
        --image-kind "${ICS_NATIVEAOT_IMAGE_KIND}"
        --execution-mode "${ICS_NATIVEAOT_EXECUTION_MODE}"
        --output "${ICS_USER_LINKER_SCRIPT}"
    )
    if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
        list(APPEND _ics_nativeaot_layout_args
            --frozencore-elf "${ICS_NATIVEAOT_FROZENCORE_ELF}"
            --nm "${CMAKE_NM}"
        )
    endif()
    execute_process(
        COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND}
            "${_ics_nativeaot_linker_generator}"
            ${_ics_nativeaot_layout_args}
        RESULT_VARIABLE _ics_nativeaot_linker_result
        COMMAND_ECHO STDOUT
    )
    if(NOT _ics_nativeaot_linker_result EQUAL 0 OR NOT EXISTS "${ICS_USER_LINKER_SCRIPT}")
        message(FATAL_ERROR
            "Failed to generate ${ICS_NATIVEAOT_IMAGE_KIND} ${ICS_NATIVEAOT_EXECUTION_MODE} linker script")
    endif()
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${ICS_NATIVEAOT_LAYOUT}"
        "${_ics_nativeaot_linker_generator}")
endif()

set(ICS_NATIVEAOT_USER_SOURCES
    "${ICS_NATIVEAOT_USER_SDK}/build/nativeaot/src/IcsUserAotImageHeader.c"
    "${ICS_NATIVEAOT_USER_SDK}/build/nativeaot/src/GetExportAddressTemplate.c"
)

set(ICS_NATIVEAOT_USER_OBJECTS "" CACHE STRING "Required user object files (.o), semicolon-separated. Relative paths are resolved from CMAKE_CURRENT_LIST_DIR")
if(NOT ICS_NATIVEAOT_USER_OBJECTS)
    message(FATAL_ERROR "Please set ICS_NATIVEAOT_USER_OBJECTS, e.g. -DICS_NATIVEAOT_USER_OBJECTS=foo.o or -DICS_NATIVEAOT_USER_OBJECTS=foo.o;bar.o")
endif()

set(ICS_NATIVEAOT_USER_OBJECTS_RESOLVED)
foreach(_obj IN LISTS ICS_NATIVEAOT_USER_OBJECTS)
    if(IS_ABSOLUTE "${_obj}")
        list(APPEND ICS_NATIVEAOT_USER_OBJECTS_RESOLVED "${_obj}")
    else()
        list(APPEND ICS_NATIVEAOT_USER_OBJECTS_RESOLVED "${CMAKE_CURRENT_LIST_DIR}/${_obj}")
    endif()
endforeach()

if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    if(NOT ICS_NATIVEAOT_LINKER_ROOTS OR
       NOT EXISTS "${ICS_NATIVEAOT_LINKER_ROOTS}")
        message(FATAL_ERROR
            "ILC-generated ${ICS_NATIVEAOT_IMAGE_KIND} linker roots are missing: ${ICS_NATIVEAOT_LINKER_ROOTS}")
    endif()
endif()

if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    set(_ics_frozencore_exports_tool
        "${ICS_NATIVEAOT_USER_LINKED_TOOL_DIR}/gen_frozencore_exports_ld.py")
    if(NOT EXISTS "${_ics_frozencore_exports_tool}")
        message(FATAL_ERROR
            "FrozenCore exports LD generator not found: ${_ics_frozencore_exports_tool}")
    endif()
    execute_process(
        COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND}
            "${_ics_frozencore_exports_tool}"
            --verify
            --elf "${ICS_NATIVEAOT_FROZENCORE_ELF}"
            --symbols "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}"
            --output "${ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD}"
            --nm "${CMAKE_NM}"
        RESULT_VARIABLE _ics_frozencore_exports_verify_result
        COMMAND_ECHO STDOUT
    )
    if(NOT _ics_frozencore_exports_verify_result EQUAL 0)
        message(FATAL_ERROR
            "FrozenCore exports LD verification failed for ${ICS_NATIVEAOT_FROZENCORE_ELF}")
    endif()

    set(_ics_frozencore_imports_ld
        "${CMAKE_BINARY_DIR}/FrozenCore.imports.ld")
    set(_ics_frozencore_consumer_args)
    foreach(_obj IN LISTS ICS_NATIVEAOT_USER_OBJECTS_RESOLVED)
        list(APPEND _ics_frozencore_consumer_args --consumer "${_obj}")
    endforeach()
    execute_process(
        COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND}
            "${_ics_frozencore_exports_tool}"
            --elf "${ICS_NATIVEAOT_FROZENCORE_ELF}"
            --symbols "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}"
            --output "${_ics_frozencore_imports_ld}"
            --nm "${CMAKE_NM}"
            ${_ics_frozencore_consumer_args}
        RESULT_VARIABLE _ics_frozencore_imports_result
        COMMAND_ECHO STDOUT
    )
    if(NOT _ics_frozencore_imports_result EQUAL 0 OR
       NOT EXISTS "${_ics_frozencore_imports_ld}")
        message(FATAL_ERROR
            "Failed to generate UserApp-specific FrozenCore imports LD")
    endif()
    list(APPEND ICS_USER_LINK_EXTRA_OPTIONS
        "-Wl,-T${_ics_frozencore_imports_ld}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS
        "${ICS_NATIVEAOT_FROZENCORE_ELF}"
        "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}"
        "${ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD}"
        ${ICS_NATIVEAOT_USER_OBJECTS_RESOLVED}
        "${_ics_frozencore_exports_tool}")
endif()

# __modules is discovered through linker-defined start/end addresses, which do
# not create a relocation back to the input section. Derive each NativeAOT
# module descriptor symbol and root that symbol explicitly so --gc-sections can
# retain the required module header without a linker-script retention directive.
set(_ics_nativeaot_module_root_found FALSE)
foreach(_obj IN LISTS ICS_NATIVEAOT_USER_OBJECTS_RESOLVED)
    execute_process(
        COMMAND "${CMAKE_NM}" -P --defined-only "${_obj}"
        RESULT_VARIABLE _ics_module_nm_result
        OUTPUT_VARIABLE _ics_module_nm_output
    )
    if(NOT _ics_module_nm_result EQUAL 0)
        message(FATAL_ERROR "Failed to inspect NativeAOT module roots in ${_obj}")
    endif()
    string(REPLACE "\r\n" "\n" _ics_module_nm_output "${_ics_module_nm_output}")
    string(REPLACE "\n" ";" _ics_module_nm_lines "${_ics_module_nm_output}")
    foreach(_line IN LISTS _ics_module_nm_lines)
        if(_line MATCHES "^([^ ]*__Module) [Dd] ")
            set(_ics_module_symbol "${CMAKE_MATCH_1}")
            if((ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
                ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp") AND
               NOT _ics_module_symbol MATCHES "^${ICS_NATIVEAOT_IMAGE_KIND}_")
                message(FATAL_ERROR
                    "Split-image NativeAOT module symbol is not image-qualified: ${_ics_module_symbol}")
            endif()
            list(APPEND ICS_USER_LINK_EXTRA_OPTIONS
                "-Wl,--undefined=${_ics_module_symbol}")
            set(_ics_nativeaot_module_root_found TRUE)
        endif()
    endforeach()
endforeach()
if(NOT _ics_nativeaot_module_root_found)
    message(FATAL_ERROR "No NativeAOT __modules descriptor symbol was found")
endif()

if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    # The image header is consumed by the external loader, so no relocation
    # inside the image naturally roots it. Keep that ABI entry point explicit.
    list(APPEND ICS_USER_LINK_EXTRA_OPTIONS
        "-Wl,--undefined=g_icsUserAotImageHeader"
        "-Wl,--undefined=ics_user_get_export_address")
endif()

if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    # ILC writes one --undefined option for each relocation-invisible native
    # asset. FrozenCore adds its ABI physical ledger; both split images include
    # every hydration target. The response file keeps those COMDAT sections
    # alive under --gc-sections without an anchor table in firmware.
    list(APPEND ICS_USER_LINK_EXTRA_OPTIONS
        "SHELL:@${ICS_NATIVEAOT_LINKER_ROOTS}")
    if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore")
        list(APPEND ICS_USER_LINK_EXTRA_OPTIONS "-Wl,--undefined=RhBoxAny")
    endif()
endif()

add_executable(${ICS_NATIVEAOT_USER_TARGET_NAME} ${ICS_NATIVEAOT_USER_SOURCES} ${ICS_NATIVEAOT_USER_OBJECTS_RESOLVED})
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore" OR
   ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    set_property(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} APPEND PROPERTY
        LINK_DEPENDS
            "${ICS_USER_LINKER_SCRIPT}"
            "${ICS_NATIVEAOT_LAYOUT}"
            "${_ics_nativeaot_linker_generator}")
endif()
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    set_property(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} APPEND PROPERTY
        LINK_DEPENDS
            "${ICS_NATIVEAOT_FROZENCORE_ELF}"
            "${ICS_NATIVEAOT_FROZENCORE_EXPORTS_LD}"
            "${_ics_frozencore_imports_ld}"
            "${_ics_frozencore_exports_tool}")
endif()
# Full and UserApp may compile additional user C/C++ sources supplied by the
# generated project or board package. FrozenCore and Monolithic do not load it.
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full" OR ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    set(NUTTX_APPS_DIR "${ICS_NATIVEAOT_USER_LIBS}")
    set(NUTTX_BOARD_DIR "${ICS_NATIVEAOT_USER_LIBS}")
    if(ICS_NATIVEAOT_USER_PROJECT_DIR)
        set(ICS_NATIVEAOT_USER_NUTTX_BUILD_CMAKE "${ICS_NATIVEAOT_USER_PROJECT_DIR}/Bsp/nuttx_build.cmake")
    else()
        # Compatibility for standalone projects that invoke this template directly.
        set(ICS_NATIVEAOT_USER_NUTTX_BUILD_CMAKE "${CMAKE_CURRENT_LIST_DIR}/../Bsp/nuttx_build.cmake")
    endif()
    set(ICS_NATIVEAOT_BOARD_NUTTX_BUILD_CMAKE "${ICS_BOARD_SUPPORT_PACKAGE}/Bsp/nuttx_build.cmake")
    if(EXISTS "${ICS_NATIVEAOT_USER_NUTTX_BUILD_CMAKE}")
        include("${ICS_NATIVEAOT_USER_NUTTX_BUILD_CMAKE}")
    elseif(EXISTS "${ICS_NATIVEAOT_BOARD_NUTTX_BUILD_CMAKE}")
        include("${ICS_NATIVEAOT_BOARD_NUTTX_BUILD_CMAKE}")
    endif()
endif()

set(ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE "" CACHE FILEPATH "Optional CMake file defining user static libraries")
set(ICS_NATIVEAOT_USER_STATIC_LIBS "")
set(ICS_NATIVEAOT_USER_WHOLE_ARCHIVE_LIBS "")
if(ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE)
    file(TO_CMAKE_PATH "${ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE}" ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE)
    if(EXISTS "${ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE}")
        include("${ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE}")
        set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${ICS_NATIVEAOT_USER_EXTRA_LIBS_CMAKE}")
    endif()
endif()
if(ICS_NATIVEAOT_USER_STATIC_LIBS OR ICS_NATIVEAOT_USER_WHOLE_ARCHIVE_LIBS)
    set_property(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} APPEND PROPERTY
        LINK_DEPENDS
            ${ICS_NATIVEAOT_USER_STATIC_LIBS}
            ${ICS_NATIVEAOT_USER_WHOLE_ARCHIVE_LIBS})
endif()
if(ICS_NATIVEAOT_USER_WHOLE_ARCHIVE_LIBS)
    target_link_libraries(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE
        -Wl,--whole-archive
        ${ICS_NATIVEAOT_USER_WHOLE_ARCHIVE_LIBS}
        -Wl,--no-whole-archive
    )
endif()
if(ICS_NATIVEAOT_USER_STATIC_LIBS)
    target_link_libraries(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE
        -Wl,--start-group
        ${ICS_NATIVEAOT_USER_STATIC_LIBS}
        ${ICS_NATIVEAOT_USER_LIBRARIES}
        -Wl,--end-group
    )
else()
    target_link_libraries(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ${ICS_NATIVEAOT_USER_LIBRARIES})
endif()
if(EXISTS "${ICS_NATIVEAOT_USER_LVGL_LIB}")
    target_link_libraries(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE
        -Wl,--whole-archive
        ${ICS_NATIVEAOT_USER_LVGL_LIB}
        -Wl,--no-whole-archive
    )
endif()

target_compile_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ${ICS_NATIVEAOT_USER_ARCH_FLAGS})
target_compile_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE $<$<COMPILE_LANGUAGE:C>:${ICS_NATIVEAOT_USER_C_COMPILE_FLAGS}>)
target_compile_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE $<$<COMPILE_LANGUAGE:CXX>:${ICS_NATIVEAOT_USER_CXX_COMPILE_FLAGS}>)
target_compile_definitions(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ${ICS_NATIVEAOT_USER_DEFINITIONS})
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore")
    target_compile_definitions(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ICS_NATIVEAOT_IMAGE_FROZENCORE)
elseif(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "UserApp")
    target_compile_definitions(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ICS_NATIVEAOT_IMAGE_USERAPP)
elseif(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Monolithic")
    target_compile_definitions(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ICS_NATIVEAOT_IMAGE_MONOLITHIC)
elseif(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "Full")
    target_compile_definitions(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ICS_NATIVEAOT_IMAGE_FULL)
else()
    message(FATAL_ERROR "Invalid ICS_NATIVEAOT_IMAGE_KIND: ${ICS_NATIVEAOT_IMAGE_KIND}. Expected Monolithic, Full, FrozenCore, or UserApp.")
endif()
target_include_directories(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ${ICS_NATIVEAOT_USER_INCLUDE_DIRS})

target_link_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ${ICS_NATIVEAOT_USER_ARCH_FLAGS})
target_link_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE ${ICS_NATIVEAOT_USER_UNWIND_WRAP_LINK_FLAGS})
if(NOT CMAKE_HOST_WIN32)
    target_link_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE
        "-Wl,--no-warn-mismatch"
    )
endif()

target_link_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE
    "-nostartfiles"
    "-nostdlib"
    "-T${ICS_USER_LINKER_SCRIPT}"
    "-T${ICS_NATIVEAOT_USER_LINKER_DIR}/nuttx_symbols.ld"
    ${ICS_USER_LINK_EXTRA_OPTIONS}
    "-Wl,-Map=${CMAKE_BINARY_DIR}/${ICS_NATIVEAOT_USER_TARGET_BASENAME}.map"
    "-Wl,--gc-sections"
    "-Wl,--print-memory-usage"
)
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore")
    target_link_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE "-Wl,-e,__managed__Startup")
else()
    target_link_options(${ICS_NATIVEAOT_USER_TARGET_NAME} PRIVATE "-Wl,-e,__managed__Main")
endif()

set(ICS_NATIVEAOT_USER_BIN "${CMAKE_BINARY_DIR}/${ICS_NATIVEAOT_USER_TARGET_BASENAME}.bin")
set(ICS_NATIVEAOT_USER_MAP "${CMAKE_BINARY_DIR}/${ICS_NATIVEAOT_USER_TARGET_BASENAME}.map")
set(ICS_NATIVEAOT_USER_PAYLOAD_S19 "${CMAKE_BINARY_DIR}/${ICS_NATIVEAOT_USER_TARGET_BASENAME}.payload.s19")
set(ICS_NATIVEAOT_USER_PACK_S19 "${CMAKE_BINARY_DIR}/${ICS_NATIVEAOT_USER_TARGET_BASENAME}.pack.s19")
set(ICS_NATIVEAOT_USER_PACK_BIN "${CMAKE_BINARY_DIR}/${ICS_NATIVEAOT_USER_TARGET_BASENAME}.pack.bin")
set(ICS_NATIVEAOT_USER_LINKED_JSON "$<TARGET_FILE_DIR:${ICS_NATIVEAOT_USER_TARGET_NAME}>/managed_debug_index.linked.json")

if(_ics_nativeaot_binmake_enabled)
    set_property(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} APPEND PROPERTY
        LINK_DEPENDS
            "${ICS_NATIVEAOT_BINMAKE_TOOL}"
            "${ICS_NATIVEAOT_BINMAKE_CONFIG}"
            "${ICS_NATIVEAOT_BINMAKE_KEY}")
endif()

add_custom_command(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${ICS_NATIVEAOT_USER_TARGET_NAME}> ${ICS_NATIVEAOT_USER_BIN}
    COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND}
        "${ICS_NATIVEAOT_USER_LINKED_TOOL_DIR}/post_link_crc.py"
        $<TARGET_FILE:${ICS_NATIVEAOT_USER_TARGET_NAME}>
        --bin ${ICS_NATIVEAOT_USER_BIN}
        --srec ${ICS_NATIVEAOT_USER_PAYLOAD_S19}
        --objcopy ${CMAKE_OBJCOPY}
        --nm ${CMAKE_NM}
    COMMENT "Patching ${ICS_NATIVEAOT_USER_TARGET_NAME} CRC32 and generating Raw S19"
    VERBATIM
)

if(_ics_nativeaot_binmake_enabled)
    add_custom_command(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} POST_BUILD
        COMMAND "${ICS_NATIVEAOT_BINMAKE_TOOL}" GenerateS19V13
            -i "${ICS_NATIVEAOT_USER_PAYLOAD_S19}"
            -c "${ICS_NATIVEAOT_BINMAKE_CONFIG}"
            -k "${ICS_NATIVEAOT_BINMAKE_KEY}"
            -f 16 -b 0xff -a 16
            -o "${ICS_NATIVEAOT_USER_PACK_S19}"
        COMMAND "${ICS_NATIVEAOT_BINMAKE_TOOL}" S19ToBin
            -i "${ICS_NATIVEAOT_USER_PACK_S19}"
            -o "${ICS_NATIVEAOT_USER_PACK_BIN}"
            -b 0xff
        COMMENT "Packaging ${ICS_NATIVEAOT_USER_TARGET_NAME} with BinMake"
        VERBATIM
    )
endif()

# FrozenCore POST_BUILD: prune the contract against the final linked ELF.
# UserApp layout generation belongs to the UserApp build because boards may
# support both RAM and XIP execution and FrozenCore cannot choose between them.
if(ICS_NATIVEAOT_IMAGE_KIND STREQUAL "FrozenCore")
    set(ICS_FROZENCORE_TOOLS_DIR "${ICS_NATIVEAOT_USER_LINKED_TOOL_DIR}")
    set(ICS_FROZENCORE_EXPORTS_TOOL
        "${ICS_FROZENCORE_TOOLS_DIR}/gen_frozencore_exports_ld.py")
    set(ICS_FROZENCORE_EXPORTS_LD
        "${CMAKE_BINARY_DIR}/FrozenCore.exports.ld")
    if(NOT ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS OR
       NOT EXISTS "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}")
        message(FATAL_ERROR
            "ILC-generated FrozenCore export symbols not found: ${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}")
    endif()
    if(NOT EXISTS "${ICS_FROZENCORE_EXPORTS_TOOL}")
        message(FATAL_ERROR
            "FrozenCore exports LD generator not found: ${ICS_FROZENCORE_EXPORTS_TOOL}")
    endif()
    set_property(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} APPEND PROPERTY
        LINK_DEPENDS
            "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}"
            "${ICS_FROZENCORE_EXPORTS_TOOL}")
    add_custom_command(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} POST_BUILD
        COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND}
            "${ICS_FROZENCORE_TOOLS_DIR}/prune_frozencore_contract.py"
            --contract "${ICS_NATIVEAOT_FROZENCORE_CONTRACT}"
            --elf $<TARGET_FILE:${ICS_NATIVEAOT_USER_TARGET_NAME}>
            --nm "${CMAKE_NM}"
        COMMENT "Pruning FrozenCore contract against final ELF"
    )
    add_custom_command(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} POST_BUILD
        COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND}
            "${ICS_FROZENCORE_EXPORTS_TOOL}"
            --elf $<TARGET_FILE:${ICS_NATIVEAOT_USER_TARGET_NAME}>
            --symbols "${ICS_NATIVEAOT_FROZENCORE_EXPORT_SYMBOLS}"
            --output "${ICS_FROZENCORE_EXPORTS_LD}"
            --nm "${CMAKE_NM}"
        COMMENT "Generating FrozenCore published symbol address script"
        VERBATIM
    )
endif()

if(ICS_NATIVEAOT_USER_MANAGED_DEBUG_INDEX_JSON)
    if(NOT EXISTS "${ICS_NATIVEAOT_USER_MANAGED_DEBUG_INDEX_JSON}")
        message(FATAL_ERROR "Managed debug index not found: ${ICS_NATIVEAOT_USER_MANAGED_DEBUG_INDEX_JSON}")
    endif()
    if(NOT EXISTS "${ICS_NATIVEAOT_USER_LINKED_TOOL_PY}")
        message(FATAL_ERROR "Managed debug linker not found: ${ICS_NATIVEAOT_USER_LINKED_TOOL_PY}")
    endif()
    add_custom_command(TARGET ${ICS_NATIVEAOT_USER_TARGET_NAME} POST_BUILD
        COMMAND ${ICS_NATIVEAOT_USER_PYTHON_COMMAND} "${ICS_NATIVEAOT_USER_LINKED_TOOL_PY}"
            --input-json "${ICS_NATIVEAOT_USER_MANAGED_DEBUG_INDEX_JSON}"
            --input-elf $<TARGET_FILE:${ICS_NATIVEAOT_USER_TARGET_NAME}>
            --input-map "${ICS_NATIVEAOT_USER_MAP}"
            --output-json "${ICS_NATIVEAOT_USER_LINKED_JSON}"
        COMMENT "Generating managed_debug_index.linked.json"
    )
endif()
