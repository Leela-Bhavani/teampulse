import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { Button, Card, EmptyState } from '@/components/ui';

export default function NotFoundPage() {
  return (
    <Card className="mx-auto max-w-lg">
      <EmptyState
        icon={<Compass className="h-5 w-5" />}
        title="Page not found"
        description="The page you are looking for does not exist or you do not have access to it."
        action={
          <Link to="/dashboard">
            <Button size="sm">Back to dashboard</Button>
          </Link>
        }
      />
    </Card>
  );
}
