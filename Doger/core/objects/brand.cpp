#include "brand.h"

Brand::Brand(QObject *parent)
    : QObject{parent}
{}

qint64 Brand::getId() const
{
    return id;
}

void Brand::setId(qint64 newId)
{
    id = newId;
}

const QString &Brand::getName() const
{
    return name;
}

void Brand::setName(const QString &newName)
{
    name = newName;
}
