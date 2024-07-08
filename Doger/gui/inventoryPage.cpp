#include "inventoryPage.h"
#include "ui_inventoryPage.h"

#include <QSortFilterProxyModel>

InventoryPage::InventoryPage(QWidget *parent)
    : QWidget(parent)
    , ui(new Ui::InventoryPage)
{
    ui->setupUi(this);
    previousIndex = QModelIndex();

    inventoryTableView.fetchData();
    QSortFilterProxyModel *proxyInventoryModel = new QSortFilterProxyModel(this);
    proxyInventoryModel->setSourceModel(&inventoryTableView);
    ui->inventoryView->setModel(proxyInventoryModel);
    ui->inventoryView->resizeColumnsToContents();
    ui->inventoryView->setSortingEnabled(true);
    proxyInventoryModel->sort(-1, Qt::AscendingOrder);

    ui->itemDetailView->setVisible(false);

    connect(ui->inventoryView, &QAbstractItemView::doubleClicked, this,[=](const QModelIndex &index){
        if(previousIndex == index || !ui->itemDetailView->isVisible())
            ui->itemDetailView->setVisible(!ui->itemDetailView->isVisible());

        // Update the Item detail view
        ui->itemDetailView->setItem(inventoryTableView.getItemAtIndex(index));

        previousIndex = index;
    });

    connect(ui->btn_addItem, &QPushButton::clicked, this, [=]{
        ui->itemDetailView->newItem();
        ui->itemDetailView->setVisible(true);
    });

    connect(ui->le_filter, &QLineEdit::textChanged, this, [=](const QString &string){
        inventoryTableView.filter(string);
    });


    connect(ui->itemDetailView, &ItemDetails::dbOperationPerformed, this, [=]{
        inventoryTableView.fetchData();
        ui->itemDetailView->setVisible(false);
    });
    // Set the item detail
}

InventoryPage::~InventoryPage()
{
    delete ui;
}
