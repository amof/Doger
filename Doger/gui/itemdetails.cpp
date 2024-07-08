#include "itemdetails.h"
#include "core/models/brandModel.h"
#include "core/models/categoryModel.h"
#include "core/models/gearitemModel.h"
#include "ui_itemdetails.h"

ItemDetails::ItemDetails(QWidget *parent)
    : QWidget(parent)
    , ui(new Ui::ItemDetails)
{
    ui->setupUi(this);
    connectToModel();
    updateBrandsCategories();

    connect(ui->btn_add, &QPushButton::clicked, this, [=]{
        GearItemModel().newGearItem(gearItem);
        emit dbOperationPerformed();
    });

    connect(ui->btn_update, &QPushButton::clicked, this, [=]{
        GearItemModel().updateGearItem(gearItem);
        emit dbOperationPerformed();
    });

    connect(ui->btn_delete, &QPushButton::clicked, this, [=]{
        GearItemModel().deleteGearItem(gearItem->getId());
        emit dbOperationPerformed();
    });
}

ItemDetails::~ItemDetails()
{
    delete ui;
}

void ItemDetails::setItem(GearItem *item)
{
    gearItem = item;
    ui->btn_add->hide();
    ui->btn_update->show();
    ui->btn_delete->show();
    updateView();
}

void ItemDetails::newItem()
{
    gearItem = new GearItem();
    gearItem->setCategory(categories.at(0));
    gearItem->setBrand(brands.at(0));
    ui->btn_update->hide();
    ui->btn_add->show();
    ui->btn_delete->hide();
    updateView();
}

void ItemDetails::connectToModel()
{

    connect(ui->category, &QComboBox::activated, this, [=](const int &index){
        gearItem->setCategory(categories.at(index));
    });

    connect(ui->brand, &QComboBox::activated, this, [=](const int &index){
        gearItem->setBrand(brands.at(index));
    });

    connect(ui->model, &QLineEdit::textChanged, this, [=](const QString &string){
        gearItem->setName(string);
    });

    connect(ui->quantity, &QLineEdit::textChanged, this, [=](const QString &string){
        gearItem->setQuantity(string.toInt());
    });

    connect(ui->weight, &QLineEdit::textChanged, this, [=](const QString &string){
        gearItem->setWeight(string.toInt());
    });

    connect(ui->purchasePrice, &QLineEdit::textChanged, this, [=](const QString &string){
        gearItem->setPurchasePrice(string.toInt());
    });

    connect(ui->purchaseDate, &QDateEdit::dateChanged, this, [=](const QDate &date){
        gearItem->setPurchaseDate(date);
    });

    connect(ui->url, &QLineEdit::textChanged, this, [=](const QString &string){
        gearItem->setUlrManufacturer(string);
    });

    connect(ui->note, &QTextEdit::textChanged, this, [=]{
        gearItem->setNote(ui->note->toPlainText());
    });


    connect(ui->wishList, &QCheckBox::clicked, this, [=](const bool &checked){
        gearItem->setWishList(checked);
    });


}

void ItemDetails::updateView()
{
    ui->model->setText(gearItem->getName());
    ui->quantity->setText(QString::number(gearItem->getQuantity()));
    ui->weight->setText(QString::number(gearItem->getWeight()));
    ui->purchasePrice->setText(QString::number(gearItem->getPurchasePrice()));
    ui->url->setText(gearItem->getUlrManufacturer());
    ui->note->setText(gearItem->getNote());
    if(gearItem->getWishList() == true)
        ui->wishList->setCheckState(Qt::Checked);
    ui->purchaseDate->setDate(gearItem->getPurchaseDate());

    ui->category->setCurrentText(gearItem->getCategory()->getName());
    ui->brand->setCurrentText(gearItem->getBrand()->getName());
}

void ItemDetails::updateBrandsCategories()
{
    brands = BrandModel().getBrands();
    categories = CategoryModel().getCategories();

    ui->brand->clear();
    ui->category->clear();

    foreach (Brand *brand, brands) {
        ui->brand->addItem(brand->getName());
    }

    foreach (Category *category, categories) {
        ui->category->addItem(category->getName());
    }
}
