# Test Fixtures

Contained within this folder are smaller test files for use with testing different functions of the application. 
This document outlines what each fixture is for, and if applicable where it originates from.

## example_settings.sedrix.toml

An example of every setting Sedrix reads from a `settings.sedrix.toml`, with comments explaining them. No test uses it yet.
To load it with Sedrix, copy it to a file named `settings.sedrix.toml`, since other names are rejected.

## file_read_test.txt

The [File Read Test](./file_read_test.txt) is a small, one line file that is used to test the file reader capabilities
of Sedrix, it's a single line, making it quick to read.

## sacr_pyproject.toml

This UV project file is the defining pyproject for SACR's 4.0.0-beta.2. It's purpose is to test the Toml reading capabilities
including UV Project schema parsing.
