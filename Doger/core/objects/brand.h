#ifndef BRAND_H
#define BRAND_H

#include <QObject>

class Brand : public QObject
{
    Q_OBJECT
public:
    explicit Brand(QObject *parent = nullptr);

    qint64 getId() const;
    void setId(qint64 newId);

    const QString &getName() const;
    void setName(const QString &newName);

signals:
private:
    qint32 id;
    QString name;
};

#endif // BRAND_H
