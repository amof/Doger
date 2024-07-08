QT       += core gui sql

greaterThan(QT_MAJOR_VERSION, 4): QT += widgets

CONFIG += c++17

# You can make your code fail to compile if it uses deprecated APIs.
# In order to do so, uncomment the following line.
#DEFINES += QT_DISABLE_DEPRECATED_BEFORE=0x060000    # disables all the APIs deprecated before Qt 6.0.0

SOURCES += \
    core/models/brandModel.cpp \
    core/models/categoryModel.cpp \
    core/models/gearitemModel.cpp \
    core/objects/brand.cpp \
    core/objects/category.cpp \
    core/objects/gearitem.cpp \
    core/objects/triplist.cpp \
    core/viewModels/inventoryTableView.cpp \
    gui/inventoryPage.cpp \
    gui/itemdetails.cpp \
    main.cpp \
    gui/mainwindow.cpp

HEADERS += \
    core/models/brandModel.h \
    core/models/categoryModel.h \
    core/models/gearitemModel.h \
    core/objects/brand.h \
    core/objects/category.h \
    core/objects/gearitem.h \
    core/objects/triplist.h \
    core/viewModels/inventoryTableView.h \
    gui/inventoryPage.h \
    gui/itemdetails.h \
    gui/mainwindow.h

FORMS += \
    gui/inventoryPage.ui \
    gui/itemdetails.ui \
    gui/mainwindow.ui

TRANSLATIONS += \
    Doger_fr_FR.ts
CONFIG += lrelease
CONFIG += embed_translations

# Default rules for deployment.
qnx: target.path = /tmp/$${TARGET}/bin
else: unix:!android: target.path = /opt/$${TARGET}/bin
!isEmpty(target.path): INSTALLS += target
