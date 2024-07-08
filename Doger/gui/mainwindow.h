#ifndef MAINWINDOW_H
#define MAINWINDOW_H

#include "gui/inventoryPage.h"
#include "qsqldatabase.h"
#include <QMainWindow>

QT_BEGIN_NAMESPACE
namespace Ui {
class MainWindow;
}
QT_END_NAMESPACE

class MainWindow : public QMainWindow
{
    Q_OBJECT

public:
    MainWindow(QWidget *parent = nullptr);
    ~MainWindow();

private:
    Ui::MainWindow *ui;
    QSqlDatabase db;
    InventoryPage *inventoryPage;
};
#endif // MAINWINDOW_H
