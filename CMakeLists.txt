cmake_minimum_required(VERSION 3.20)

project(FLOOD_Flood_Propagation_Analysis_and_Simulation_Engine
    VERSION 1.0.0
    DESCRIPTION "A reproducible grid-based flood propagation analysis and simulation engine"
    LANGUAGES CXX
)

include(CTest)

add_executable(flood_simulator
    main.cpp
    src/simulator.cpp
)
target_include_directories(flood_simulator PRIVATE include)
target_compile_features(flood_simulator PRIVATE cxx_std_17)
target_compile_definitions(flood_simulator PRIVATE FLOOD_VERSION=\"${PROJECT_VERSION}\")

if(MSVC)
    target_compile_options(flood_simulator PRIVATE /W4 /WX /permissive-)
else()
    target_compile_options(flood_simulator PRIVATE -Wall -Wextra -Wpedantic -Wconversion -Wshadow -Werror)
endif()

if(BUILD_TESTING)
    find_package(Python3 COMPONENTS Interpreter)
    if(Python3_Interpreter_FOUND)
        add_test(
            NAME flood_cli_integration
            COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_cli.py"
                    --executable "$<TARGET_FILE:flood_simulator>"
        )
    else()
        message(WARNING "Python 3 was not found; CLI integration tests will not be registered")
    endif()
endif()
