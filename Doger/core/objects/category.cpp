#include "category.h"

Category::Category(QObject *parent)
    : QObject{parent}
{
}

qint64 Category::getId() const
{
    return id;
}

void Category::setId(qint64 newId)
{
    id = newId;
}

const QString &Category::getName() const
{
    return name;
}

void Category::setName(const QString &newName)
{
    name = newName;
}
