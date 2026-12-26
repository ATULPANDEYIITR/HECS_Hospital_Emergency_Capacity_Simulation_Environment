if(NOT DEFINED HECS_EXECUTABLE OR NOT DEFINED HECS_OUTPUT_DIR)
    message(FATAL_ERROR "HECS_EXECUTABLE and HECS_OUTPUT_DIR are required")
endif()

set(single_file "${HECS_OUTPUT_DIR}/hecs-single-test.json")
set(monte_file "${HECS_OUTPUT_DIR}/hecs-monte-carlo-test.json")
file(REMOVE "${single_file}" "${monte_file}")

execute_process(
    COMMAND "${HECS_EXECUTABLE}" --hours 2 --arrival-rate 4 --seed 42 --json "${single_file}"
    RESULT_VARIABLE single_result
    ERROR_VARIABLE single_error
)
if(NOT single_result EQUAL 0 OR NOT EXISTS "${single_file}")
    message(FATAL_ERROR "Single-run JSON export failed: ${single_error}")
endif()
file(READ "${single_file}" single_json)
string(JSON single_schema ERROR_VARIABLE json_error GET "${single_json}" schema_version)
if(json_error OR NOT single_schema EQUAL 1)
    message(FATAL_ERROR "Single-run JSON schema_version is invalid: ${json_error}")
endif()
string(JSON single_mode GET "${single_json}" mode)
if(NOT single_mode STREQUAL "single")
    message(FATAL_ERROR "Single-run JSON mode is incorrect")
endif()
string(JSON single_arrivals GET "${single_json}" summary total_arrivals)
string(JSON single_timeline_length LENGTH "${single_json}" timeline)
if(single_arrivals LESS 0 OR single_timeline_length LESS 1)
    message(FATAL_ERROR "Single-run JSON is missing summary or timeline data")
endif()

execute_process(
    COMMAND "${HECS_EXECUTABLE}" --hours 2 --arrival-rate 4 --replications 3 --seed 42 --json "${monte_file}"
    RESULT_VARIABLE monte_result
    ERROR_VARIABLE monte_error
)
if(NOT monte_result EQUAL 0 OR NOT EXISTS "${monte_file}")
    message(FATAL_ERROR "Monte Carlo JSON export failed: ${monte_error}")
endif()
file(READ "${monte_file}" monte_json)
string(JSON monte_mode GET "${monte_json}" mode)
string(JSON monte_replications GET "${monte_json}" monte_carlo replications)
string(JSON monte_first_seed GET "${monte_json}" monte_carlo first_seed)
string(JSON monte_metrics GET "${monte_json}" monte_carlo metrics total_arrivals mean)
string(JSON monte_timeline_length LENGTH "${monte_json}" timeline)
if(NOT monte_mode STREQUAL "monte_carlo" OR NOT monte_replications EQUAL 3 OR
   NOT monte_first_seed EQUAL 42 OR monte_metrics LESS 0 OR monte_timeline_length LESS 1)
    message(FATAL_ERROR "Monte Carlo JSON is missing expected estimate, provenance or timeline data")
endif()
