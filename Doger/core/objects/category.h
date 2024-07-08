#ifndef CATEGORY_H
#define CATEGORY_H

#include <QObject>

class Category : public QObject
{
    Q_OBJECT
public:
    explicit Category(QObject *parent = nullptr);

    qint64 getId() const;
    void setId(qint64 newId);

    const QString &getName() const;
    void setName(const QString &newName);

signals:
private:
    qint32 id;
    QString name;
};

#endif // CATEGORY_H
