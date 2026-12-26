cmake_minimum_required(VERSION 3.20)

project(HECS_Hospital_Emergency_Capacity_Simulation_Environment
    VERSION 1.5.0
    DESCRIPTION "Operational hospital emergency capacity simulation"
    LANGUAGES CXX
)

option(HECS_BUILD_TESTS "Build the HECS test suite" ON)
option(HECS_ENABLE_SANITIZERS "Enable AddressSanitizer and UndefinedBehaviorSanitizer" OFF)
set(CMAKE_CXX_EXTENSIONS OFF)

if(HECS_ENABLE_SANITIZERS)
    if(NOT CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        message(FATAL_ERROR "HECS_ENABLE_SANITIZERS requires GCC or Clang.")
    endif()
    add_compile_options(-fsanitize=address,undefined -fno-omit-frame-pointer)
    add_link_options(-fsanitize=address,undefined)
endif()

add_library(hecs_simulator src/simulator.cpp src/monte_carlo.cpp)
target_include_directories(hecs_simulator PUBLIC include)
target_compile_features(hecs_simulator PUBLIC cxx_std_17)

add_executable(hecs_sim main.cpp)
target_link_libraries(hecs_sim PRIVATE hecs_simulator)
set_target_properties(hecs_sim PROPERTIES OUTPUT_NAME hecs_sim)

if(MSVC)
    target_compile_options(hecs_simulator PRIVATE /W4 /permissive-)
    target_compile_options(hecs_sim PRIVATE /W4 /permissive-)
else()
    target_compile_options(hecs_simulator PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow)
    target_compile_options(hecs_sim PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow)
endif()

if(HECS_BUILD_TESTS)
    enable_testing()
    add_executable(hecs_tests tests/test_simulator.cpp)
    target_link_libraries(hecs_tests PRIVATE hecs_simulator)
    if(MSVC)
        target_compile_options(hecs_tests PRIVATE /W4 /permissive-)
    else()
        target_compile_options(hecs_tests PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow)
    endif()
    add_test(NAME hecs_unit_tests COMMAND hecs_tests)
    add_test(NAME hecs_cli_help COMMAND hecs_sim --help)
    add_test(NAME hecs_cli_smoke COMMAND hecs_sim --hours 2 --arrival-rate 4 --seed 42)
    add_test(NAME hecs_cli_rejects_invalid_input COMMAND hecs_sim --arrival-rate -1)
    set_tests_properties(hecs_cli_rejects_invalid_input PROPERTIES WILL_FAIL TRUE)
    add_test(NAME hecs_cli_custom_acuity COMMAND hecs_sim
        --hours 2 --arrival-rate 3
        --critical-share 0.5 --urgent-share 0.3 --standard-share 0.2
        --critical-admission-probability 0.9
        --urgent-admission-probability 0.5
        --standard-admission-probability 0.1
        --seed 7
    )
    add_test(NAME hecs_cli_rejects_invalid_acuity_mix COMMAND hecs_sim
        --critical-share 0.5 --urgent-share 0.5 --standard-share 0.5
    )
    set_tests_properties(hecs_cli_rejects_invalid_acuity_mix PROPERTIES WILL_FAIL TRUE)
    add_test(NAME hecs_cli_diurnal_profile COMMAND hecs_sim
        --hours 24 --arrival-rate 8 --arrival-profile diurnal --seed 42
    )
    add_test(NAME hecs_cli_rejects_invalid_arrival_profile COMMAND hecs_sim
        --arrival-profile hourly
    )
    set_tests_properties(hecs_cli_rejects_invalid_arrival_profile PROPERTIES WILL_FAIL TRUE)
    add_test(NAME hecs_cli_monte_carlo COMMAND hecs_sim
        --hours 2 --arrival-rate 4 --replications 4 --seed 42
    )
    add_test(NAME hecs_cli_rejects_zero_replications COMMAND hecs_sim --replications 0)
    set_tests_properties(hecs_cli_rejects_zero_replications PROPERTIES WILL_FAIL TRUE)
    add_test(NAME hecs_cli_monte_carlo_summary_csv
        COMMAND ${CMAKE_COMMAND}
            -DHECS_EXECUTABLE=$<TARGET_FILE:hecs_sim>
            -DHECS_OUTPUT_FILE=${CMAKE_CURRENT_BINARY_DIR}/hecs-monte-carlo-summary-test.csv
            -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_monte_carlo_csv.cmake
    )
    add_test(NAME hecs_cli_monte_carlo_timeline_csv
        COMMAND ${CMAKE_COMMAND}
            -DHECS_EXECUTABLE=$<TARGET_FILE:hecs_sim>
            -DHECS_OUTPUT_FILE=${CMAKE_CURRENT_BINARY_DIR}/hecs-monte-carlo-timeline-test.csv
            -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_monte_carlo_timeline.cmake
    )
    add_test(NAME hecs_cli_json_exports
        COMMAND ${CMAKE_COMMAND}
            -DHECS_EXECUTABLE=$<TARGET_FILE:hecs_sim>
            -DHECS_OUTPUT_DIR=${CMAKE_CURRENT_BINARY_DIR}
            -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/check_json_output.cmake
    )
    add_test(NAME hecs_cli_rejects_summary_csv_without_replications
        COMMAND hecs_sim --summary-csv ${CMAKE_CURRENT_BINARY_DIR}/invalid-monte-carlo-summary.csv
    )
    set_tests_properties(hecs_cli_rejects_summary_csv_without_replications PROPERTIES WILL_FAIL TRUE)
endif()

install(TARGETS hecs_sim RUNTIME DESTINATION bin)
