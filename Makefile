# Selected upstream target; source and local headers remain unchanged.
ifeq ($(origin CC),default)
CC = gcc
endif
ifeq ($(origin CXX),default)
CXX = g++
endif
OPTLEVEL ?= -O2
ITERATIONS ?= 10000
INIT_VALUE ?= 3
BINARIES = sum_sequence
override CFLAGS = -Icode $(OPTLEVEL)
override CPPFLAGS = -std=c++14 -Icode $(OPTLEVEL)
override CXXFLAGS =
override LDFLAGS =
REPORT_FILE ?= report.txt
METRICS_FILE ?= metrics.json

ifeq ($(filter $(OPTLEVEL),-O0 -O1 -O2 -O3),)
$(error OPTLEVEL must be -O0/-O1/-O2/-O3)
endif
PAIR = $(notdir $(CC)):$(notdir $(CXX))
ifeq ($(filter $(PAIR),gcc:g++ clang:clang++),)
$(error CC/CXX must be a matching gcc/g++ or clang/clang++ pair)
endif
.PHONY: all clean report
all: $(BINARIES)
sum_sequence: code/sum_sequence.cpp $(wildcard code/*.h code/*.hpp)
	$(CXX) $(CPPFLAGS) $< -o $@
clean:
	rm -f *.o $(BINARIES)
report: $(BINARIES)
	python3 scripts/report.py --binary ./sum_sequence --cc $(CC) --cxx $(CXX) --opt=$(OPTLEVEL) --iterations $(ITERATIONS) --init $(INIT_VALUE) --flags='$(CPPFLAGS)' --report '$(REPORT_FILE)' --metrics '$(METRICS_FILE)'
