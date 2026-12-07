using System;

namespace Delivery;

public sealed class Order
{
    public string Id { get; }
    public decimal Paid { get; }
    public decimal Refunded { get; private set; }

    public Order(string id, decimal paid)
    {
        if (string.IsNullOrWhiteSpace(id)) throw new ArgumentException("Order id is required.", nameof(id));
        if (paid <= 0 || decimal.Round(paid, 2) != paid)
            throw new ArgumentOutOfRangeException(nameof(paid));
        Id = id;
        Paid = paid;
    }

    public void ApplyRefund(decimal amount)
    {
        if (amount <= 0 || decimal.Round(amount, 2) != amount || amount > Paid - Refunded)
            throw new ArgumentOutOfRangeException(nameof(amount));
        Refunded += amount;
    }
}
