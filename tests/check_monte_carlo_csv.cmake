if(NOT DEFINED HECS_EXECUTABLE OR NOT DEFINED HECS_OUTPUT_FILE)
    message(FATAL_ERROR "HECS_EXECUTABLE and HECS_OUTPUT_FILE are required")
endif()

execute_process(
    COMMAND "${HECS_EXECUTABLE}"
        --hours 2
        --arrival-rate 4
        --replications 4
        --seed 42
        --summary-csv "${HECS_OUTPUT_FILE}"
    RESULT_VARIABLE run_result
    OUTPUT_VARIABLE run_output
    ERROR_VARIABLE run_error
)

if(NOT run_result EQUAL 0)
    message(FATAL_ERROR "Monte Carlo summary export failed: ${run_error}")
endif()

if(NOT EXISTS "${HECS_OUTPUT_FILE}")
    message(FATAL_ERROR "Monte Carlo summary CSV was not created")
endif()

file(READ "${HECS_OUTPUT_FILE}" csv_content)
if(NOT csv_content MATCHES "^metric,replications,first_seed,last_seed,mean,standard_deviation,confidence_interval_95_lower,confidence_interval_95_upper")
    message(FATAL_ERROR "Monte Carlo summary CSV has an unexpected header")
endif()

if(NOT csv_content MATCHES "Total arrivals,4,42,45," OR
   NOT csv_content MATCHES "Average wait," OR
   NOT csv_content MATCHES "Ward bed utilisation,")
    message(FATAL_ERROR "Monte Carlo summary CSV is missing expected metric rows")
endif()

string(REGEX MATCHALL "\n" csv_newlines "${csv_content}")
list(LENGTH csv_newlines csv_row_count)
if(NOT csv_row_count EQUAL 14)
    message(FATAL_ERROR "Expected a header and 13 metric rows, received ${csv_row_count} lines")
endif()

file(REMOVE "${HECS_OUTPUT_FILE}")
