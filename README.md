# Sedrix

Sedrix is a bespoke build tool designed for use primarily with Python projects. It is designed to integrate with UV for Package and Project Management, while providing a Gradle-like interface for defining build tasks, projects, and projects.

Currently in extreme pre-development, I am still experimenting with exactly how I want the project to form. for 0.3.0, I am experimenting with other languages, frameworks, and project structures to see which one will work the best, as 0.2.0 was a good proving ground to show that a project like this is possible.

## This Branch

This branch is a rust testing ground, where I can experiment and test using a rust based CLI tool that integrates with UV.

The core application is split into a root CLI package and a core crate, with a plugins directory for built-in plugins that are natively supported for the platform, namely a Blender plugin that provides integration for Blender Extensions, themes, or addons.
