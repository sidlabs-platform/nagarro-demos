using System;

namespace Delivery;

public sealed class RefundPolicy
{
    public bool CanRefund(Order order, decimal amount)
    {
        if (order is null) throw new ArgumentNullException(nameof(order));
        return amount > 0 && decimal.Round(amount, 2) == amount
            && amount <= order.Paid - order.Refunded;
    }
}
