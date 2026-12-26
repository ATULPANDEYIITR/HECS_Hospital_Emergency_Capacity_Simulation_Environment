if(NOT DEFINED HECS_EXECUTABLE OR NOT DEFINED HECS_OUTPUT_FILE)
    message(FATAL_ERROR "HECS_EXECUTABLE and HECS_OUTPUT_FILE are required")
endif()

file(REMOVE "${HECS_OUTPUT_FILE}")
execute_process(
    COMMAND "${HECS_EXECUTABLE}"
        --hours 2
        --arrival-rate 4
        --replications 4
        --seed 42
        --csv "${HECS_OUTPUT_FILE}"
    RESULT_VARIABLE run_result
    OUTPUT_VARIABLE run_output
    ERROR_VARIABLE run_error
)

if(NOT run_result EQUAL 0)
    message(FATAL_ERROR "Monte Carlo time-series export failed: ${run_error}")
endif()
if(NOT EXISTS "${HECS_OUTPUT_FILE}")
    message(FATAL_ERROR "Monte Carlo time-series CSV was not created")
endif()

file(READ "${HECS_OUTPUT_FILE}" timeline)
string(FIND "${timeline}" "minute,expected_arrivals_per_hour,waiting," header_position)
if(header_position EQUAL -1)
    message(FATAL_ERROR "Monte Carlo time-series CSV has an unexpected header")
endif()

string(REGEX MATCH "0,4,[0-9]+,[0-9]+,[0-9]+" first_row "${timeline}")
if(first_row STREQUAL "")
    message(FATAL_ERROR "Monte Carlo time-series CSV does not contain the expected first timeline row")
endif()

string(FIND "${run_output}" "(first replication only; seed 42)" provenance_position)
if(provenance_position EQUAL -1)
    message(FATAL_ERROR "CLI output does not identify the first replication seed")
endif()
