import React from 'react';
import clsx from 'clsx';
import {NavbarSecondaryMenuFiller, ThemeClassNames} from '@docusaurus/theme-common';
import {useNavbarMobileSidebar} from '@docusaurus/theme-common/internal';
import type {Props} from '@theme/DocSidebar/Mobile';
import DocSidebarItems from '@theme/DocSidebarItems';

import SidebarSearch from '@site/src/components/SidebarSearch';

/** The theme's phone menu, with the search box above it. */
function PhoneMenu({sidebar, path}: Props): React.JSX.Element {
  const {toggle} = useNavbarMobileSidebar();
  return (
    <SidebarSearch onFollow={toggle}>
      <ul className={clsx(ThemeClassNames.docs.docSidebarMenu, 'menu__list')}>
        <DocSidebarItems
          items={sidebar}
          activePath={path}
          onItemClick={(item) => {
            // A category without a page only opens and closes its list.
            if (item.type === 'link' || (item.type === 'category' && item.href)) {
              toggle();
            }
          }}
          level={1}
        />
      </ul>
    </SidebarSearch>
  );
}

function DocSidebarMobile(props: Props): React.JSX.Element {
  return <NavbarSecondaryMenuFiller component={PhoneMenu} props={props} />;
}

export default React.memo(DocSidebarMobile);
