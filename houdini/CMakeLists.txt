# Copyright 2023-2024 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0

set(component moonrayDccPluginsHoudini)

include(GNUInstallDirs)

install(FILES
        moonray_nodes.json
        OPcustomize
    DESTINATION
        plugin/houdini
)

install(DIRECTORY
        otls
        soho
        toolbar
        python2.7libs
        python3.9libs
        python3.13libs
    DESTINATION
        plugin/houdini
)

install(FILES ../scripts/build_moonray_rendervars.py
    DESTINATION plugin/houdini/scripts)
install(DIRECTORY docs DESTINATION plugin/houdini)
