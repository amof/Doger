#include "gui\mainwindow.h"
#include "ui_mainwindow.h"

MainWindow::MainWindow(QWidget *parent)
    : QMainWindow(parent)
    , ui(new Ui::MainWindow)
{
    ui->setupUi(this);

    // Open Database
    db = QSqlDatabase::addDatabase("QSQLITE");
    db.setDatabaseName("database.db");
    if(!db.open()) qInfo()<<"Problem when opening database:" ;

    // Display page
    inventoryPage = new InventoryPage;

    // Main window
    ui->view->addWidget(inventoryPage);
}

MainWindow::~MainWindow()
{
    if(db.isOpen()){
        db.close();
        QSqlDatabase::removeDatabase("QSQLITE");
    }
    delete ui;
}
