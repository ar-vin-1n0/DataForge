import { Link } from "react-router-dom";
import { useStudio } from "../../app/context";
export default function CleanDataWizard({ id }: { id: string }) {
  const { ws } = useStudio();
  return (
    <>
      <p>
        Run a quality check to find duplicate rows and missing values. Preview
        fixes before saving a cleaned copy.
      </p>
      <Link
        className="button primary"
        to={"/w/" + ws.id + "/datasets/" + id + "?tab=Quality"}
      >
        Check selected dataset
      </Link>
    </>
  );
}
