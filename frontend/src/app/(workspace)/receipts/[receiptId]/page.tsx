import { ReceiptDetail } from "@/components/receipt-detail";

export default async function ReceiptPage({
  params,
}: PageProps<"/receipts/[receiptId]">) {
  const { receiptId } = await params;
  return <ReceiptDetail key={receiptId} receiptId={receiptId} />;
}
